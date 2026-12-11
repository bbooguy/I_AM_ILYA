from datetime import datetime
from decimal import Decimal
from unittest.mock import create_autospec, patch

import pytest

from bank.exceptions import (
    AccountFrozenError, CurrencyServiceError, DailyLimitExceededError, InsufficientFundsError,
)
from bank.external.currency_api import CurrencyAPI
from bank.models.account import DebitAccount
from bank.models.transaction import TransactionType
from bank.services.transfer_service import TransferService


@pytest.fixture
def rate_api():
    return create_autospec(CurrencyAPI, instance=True)


def test_same_currency_uses_no_rate(repository, customer_with_accounts, clock, rate_api):
    service = TransferService(repository, rate_api, clock=clock)
    debit, credit = service.transfer("d1", "d2", Decimal("5"))
    assert repository.get_account("d1").balance == Decimal("95")
    assert repository.get_account("d2").balance == Decimal("5")
    assert (debit.kind, credit.kind) == (TransactionType.TRANSFER_OUT, TransactionType.TRANSFER_IN)
    assert debit.at == credit.at == clock()
    rate_api.get_rate.assert_not_called()


def test_transfer_queries_correct_currency_pair(repository, customer_with_accounts, clock, rate_api):
    usd = repository.add_account(DebitAccount("usd", "c1", "USD"))
    rate_api.get_rate.return_value = Decimal("0.013")
    TransferService(repository, rate_api, clock=clock).transfer("d1", "usd", Decimal("2"))
    assert usd.balance == Decimal("0.03")
    rate_api.get_rate.assert_called_once_with("RUB", "USD")


def test_fx_failure_leaves_balances_and_history(repository, customer_with_accounts, clock, rate_api):
    sender = repository.get_account("d1")
    usd = repository.add_account(DebitAccount("usd", "c1", "USD"))
    before = sender.get_history()
    rate_api.get_rate.side_effect = CurrencyServiceError("Сервис курсов недоступен")
    with pytest.raises(CurrencyServiceError, match="Сервис курсов недоступен"):
        TransferService(repository, rate_api, clock=clock).transfer("d1", "usd", Decimal("2"))
    assert (sender.balance, usd.balance) == (Decimal("100"), Decimal("0"))
    assert sender.get_history() == before and not usd.get_history()
    assert repository.transferred_on("c1", clock().date()) == 0


@pytest.mark.parametrize("fail_after_credit", [False, True])
def test_deposit_failure_rolls_back_balances_history_and_limit(
    repository, customer_with_accounts, clock, rate_api, fail_after_credit,
):
    sender = repository.get_account("d1")
    recipient = repository.get_account("d2")
    before = sender.get_history()
    original_deposit = recipient.deposit

    def fail(*args, **kwargs):
        assert sender.balance == Decimal("95")
        if fail_after_credit:
            original_deposit(*args, **kwargs)
        raise RuntimeError("Ошибка зачисления")

    service = TransferService(repository, rate_api, clock=clock, daily_limit=Decimal("5"))
    with patch.object(recipient, "deposit", side_effect=fail):
        with pytest.raises(RuntimeError, match="Ошибка зачисления"):
            service.transfer("d1", "d2", Decimal("5"))
    assert (sender.balance, recipient.balance) == (Decimal("100"), Decimal("0"))
    assert sender.get_history() == before and not recipient.get_history()
    assert repository.transferred_on("c1", clock().date()) == 0
    service.transfer("d1", "d2", Decimal("5"))
    assert recipient.balance == Decimal("5")


def test_limit_is_shared_by_client_between_accounts_and_resets_at_midnight(
    repository, customer_with_accounts, clock, rate_api,
):
    repository.get_account("d2").deposit(Decimal("10"))
    service = TransferService(repository, rate_api, clock=clock, daily_limit=Decimal("10"))
    service.transfer("d1", "d2", Decimal("10"))
    with pytest.raises(DailyLimitExceededError, match="Дневной лимит клиента c1 превышен"):
        service.transfer("d2", "d1", Decimal("0.01"))
    clock.current = datetime(2027, 1, 1)
    service.transfer("d2", "d1", Decimal("10"))
    assert repository.get_account("d1").balance == Decimal("100")


def test_limit_uses_common_ruble_equivalent(repository, customer_with_accounts, clock, rate_api):
    usd = repository.add_account(DebitAccount("usd", "c1", "USD"))
    usd.deposit(Decimal("1"))
    rate_api.get_rate.return_value = Decimal("80")
    service = TransferService(repository, rate_api, clock=clock, daily_limit=Decimal("100"))
    service.transfer("usd", "d1", Decimal("1"))
    service.transfer("d1", "d2", Decimal("10"))
    with pytest.raises(DailyLimitExceededError, match="Дневной лимит клиента c1 превышен"):
        service.transfer("d1", "d2", Decimal("0.01"))


def test_transfer_rejects_same_account(repository, clock, rate_api):
    with pytest.raises(ValueError, match="Счета отправителя и получателя должны различаться"):
        TransferService(repository, rate_api, clock=clock).transfer("d1", "d1", Decimal("1"))


def test_transfer_rejects_frozen_recipient(repository, customer_with_accounts, clock, rate_api):
    recipient = repository.get_account("d2")
    recipient.is_frozen = True
    with pytest.raises(AccountFrozenError, match="Счёт d2 заблокирован"):
        TransferService(repository, rate_api, clock=clock).transfer("d1", "d2", Decimal("5"))
    assert repository.get_account("d1").balance == Decimal("100")


def test_missing_rate_for_limit_is_reported(repository, customer_with_accounts, clock, rate_api):
    account = repository.add_account(DebitAccount("gbp", "c1", "GBP"))
    account.deposit(Decimal("100"))
    with pytest.raises(CurrencyServiceError, match="Не задан курс для лимита: GBP"):
        TransferService(repository, rate_api, clock=clock).transfer("gbp", "d2", Decimal("5"))
    rate_api.get_rate.assert_not_called()


def test_transfer_with_insufficient_funds_preserves_histories_and_daily_usage(
    repository, customer_with_accounts, clock, rate_api,
):
    sender = repository.get_account("d1")
    recipient = repository.get_account("d2")
    before = sender.get_history(), recipient.get_history()
    service = TransferService(repository, rate_api, clock=clock)

    with pytest.raises(InsufficientFundsError, match="Недостаточно средств на счёте d1"):
        service.transfer("d1", "d2", Decimal("100.01"))

    assert (sender.balance, recipient.balance) == (Decimal("100"), Decimal("0"))
    assert (sender.get_history(), recipient.get_history()) == before
    assert repository.transferred_on("c1", clock().date()) == 0


def test_transfer_normalizes_currency_and_links_entries(
    repository, customer_with_accounts, clock, rate_api,
):
    repository.add_account(DebitAccount("normalized", "c1", " rub "))
    service = TransferService(repository, rate_api, clock=clock)
    debit, credit = service.transfer("d1", "normalized", Decimal("7.50"))

    assert (debit.balance_after, credit.balance_after) == (Decimal("92.50"), Decimal("7.50"))
    assert (debit.related_account_id, credit.related_account_id) == ("normalized", "d1")
    rate_api.get_rate.assert_not_called()
