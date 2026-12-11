from datetime import datetime
from decimal import Decimal

import pytest

from bank.exceptions import AccountFrozenError
from bank.models.account import SavingsAccount
from bank.models.transaction import TransactionType
from bank.services.interest_service import InterestService


def test_accrue_interest_once_per_calendar_month(clock):
    account = SavingsAccount("s1", "c1", clock=clock, annual_rate=Decimal("0.12"))
    account.deposit(Decimal("1000"))
    service = InterestService()
    december = service.accrue_monthly(account, clock())
    assert december.kind is TransactionType.INTEREST
    assert december.amount == Decimal("10.00")
    assert service.accrue_monthly(account, clock()) is None
    clock.current = datetime(2027, 1, 31, 12)
    january = service.accrue_monthly(account, clock())
    assert january.amount == Decimal("10.10")
    assert account.balance == Decimal("1020.10")


def test_no_interest_record_when_amount_rounds_to_zero(clock):
    account = SavingsAccount("s1", "c1", clock=clock)
    account.deposit(Decimal("0.01"))
    assert InterestService().accrue_monthly(account, clock()) is None
    assert len(account.get_history()) == 1


def test_zero_calculation_is_not_repeated_after_deposit_in_the_same_month(clock):
    account = SavingsAccount("s1", "c1", clock=clock)
    service = InterestService()
    assert service.accrue_monthly(account, clock()) is None
    account.deposit(Decimal("100"))
    assert service.accrue_monthly(account, clock()) is None
    assert account.balance == Decimal("100")
    assert service.accrue_monthly(account, datetime(2027, 1, 31)).amount == Decimal("1.00")


def test_interest_cannot_be_accrued_on_debit_account(funded_account, clock):
    with pytest.raises(TypeError, match="только на накопительный счёт"):
        InterestService().accrue_monthly(funded_account, clock())
    assert funded_account.balance == Decimal("100")


def test_interest_cannot_be_accrued_while_frozen(clock):
    account = SavingsAccount("s1", "c1", clock=clock)
    account.deposit(Decimal("100"))
    account.is_frozen = True
    service = InterestService()
    with pytest.raises(AccountFrozenError, match="Счёт s1 заблокирован"):
        service.accrue_monthly(account, clock())
    account.is_frozen = False
    assert service.accrue_monthly(account, clock()).amount == Decimal("1.00")
