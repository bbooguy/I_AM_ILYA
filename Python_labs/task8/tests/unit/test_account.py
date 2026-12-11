from contextlib import nullcontext
from datetime import datetime
from decimal import Decimal

import pytest

from bank.exceptions import (
    AccountFrozenError,
    InsufficientFundsError,
    InvalidAmountError,
    WithdrawalLimitError,
)
from bank.models.account import CreditAccount, SavingsAccount
from bank.models.transaction import TransactionType


@pytest.mark.parametrize("operation", ["deposit", "withdraw"])
@pytest.mark.parametrize("value", [Decimal("0"), Decimal("-1"), Decimal("NaN"), 1.5])
def test_invalid_amount_is_rejected(funded_account, operation, value):
    with pytest.raises(InvalidAmountError, match="Сумма должна быть положительным"):
        getattr(funded_account, operation)(value)
    assert funded_account.balance == Decimal("100")


@pytest.mark.parametrize(
    ("amount", "error", "balance"),
    [
        pytest.param("100", None, "0", id="exact-balance"),
        pytest.param("100.01", "Недостаточно средств на счёте d1", "100", id="over-by-cent"),
    ],
)
def test_debit_boundary(funded_account, clock, amount, error, balance):
    expectation = nullcontext() if error is None else pytest.raises(InsufficientFundsError, match=error)
    with expectation:
        transaction = funded_account.withdraw(Decimal(amount))
        assert transaction.at == clock()
        assert transaction.kind is TransactionType.WITHDRAWAL
        assert funded_account.get_history()[-1] == transaction
    assert funded_account.balance == Decimal(balance)


@pytest.mark.parametrize(
    ("amount", "error", "balance"),
    [
        pytest.param("100", None, "-100", id="exact-limit"),
        pytest.param("100.01", "Превышен кредитный лимит счёта credit", "0", id="over-by-cent"),
    ],
)
def test_credit_boundary(amount, error, balance):
    account = CreditAccount("credit", "c1", credit_limit=Decimal("100"))
    expectation = nullcontext() if error is None else pytest.raises(InsufficientFundsError, match=error)
    with expectation:
        account.withdraw(Decimal(amount))
    assert account.balance == Decimal(balance)


def test_fourth_savings_withdrawal_waits_until_new_month(clock):
    account = SavingsAccount("s1", "c1", clock=clock)
    account.deposit(Decimal("25"))
    for _ in range(3):
        account.withdraw(Decimal("1"))
    with pytest.raises(WithdrawalLimitError, match="Исчерпан лимит снятий по счёту s1"):
        account.withdraw(Decimal("1"))
    assert account.balance == Decimal("22")
    clock.current = datetime(2027, 1, 1)
    account.withdraw(Decimal("1"))
    assert account.balance == Decimal("21")


@pytest.mark.parametrize("operation", ["deposit", "withdraw", "get_history"])
def test_frozen_account_rejects_operations(funded_account, operation):
    funded_account.is_frozen = True
    args = () if operation == "get_history" else (Decimal("1"),)
    with pytest.raises(AccountFrozenError, match="Счёт d1 заблокирован"):
        getattr(funded_account, operation)(*args)


def test_negative_interest_rate_is_rejected():
    with pytest.raises(ValueError, match="Годовая ставка"):
        SavingsAccount("s1", "c1", annual_rate=Decimal("-1"))


@pytest.mark.parametrize("operation", ["deposit", "withdraw"])
def test_account_rejects_fraction_of_a_cent(funded_account, operation):
    with pytest.raises(InvalidAmountError, match="кратна одной копейке"):
        getattr(funded_account, operation)(Decimal("1.001"))
    assert funded_account.balance == Decimal("100")


def test_whole_cent_with_trailing_zero_is_valid(funded_account):
    transaction = funded_account.deposit(Decimal("1.010"))
    assert transaction.balance_after == Decimal("101.01")


@pytest.mark.parametrize("code", ["12", "РУБ", "US1"])
def test_account_rejects_malformed_currency(funded_account, code):
    with pytest.raises(ValueError, match="Некорректный код валюты"):
        type(funded_account)("other", "c1", code)


@pytest.mark.parametrize("rate", [Decimal("NaN"), Decimal("1.01"), "0.12"])
def test_savings_rejects_invalid_rate(rate):
    with pytest.raises(ValueError, match="Годовая ставка"):
        SavingsAccount("s1", "c1", annual_rate=rate)
