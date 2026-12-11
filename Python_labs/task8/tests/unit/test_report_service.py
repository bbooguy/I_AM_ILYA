from datetime import date, datetime
from decimal import Decimal

import pytest

from bank.models.account import DebitAccount
from bank.services.report_service import ReportService


def test_statement_includes_both_dates_and_orders_entries(
    repository, customer_with_accounts, funded_account, currency_stub,
):
    first = funded_account.deposit(Decimal("2"), at=datetime(2026, 12, 2, 8))
    second = funded_account.withdraw(Decimal("1"), at=datetime(2026, 12, 3, 21))
    service = ReportService(repository, currency_stub)
    assert service.statement("d1", date(2026, 12, 2), date(2026, 12, 3)) == (first, second)
    with pytest.raises(ValueError, match="Начало периода позже окончания"):
        service.statement("d1", date(2026, 12, 3), date(2026, 12, 2))


def test_total_converts_balances_into_requested_currency(repository, customer_with_accounts, currency_stub):
    account = repository.add_account(DebitAccount("usd", "c1", "USD"))
    account.deposit(Decimal("2"))
    assert ReportService(repository, currency_stub).total_balance("c1", "RUB") == Decimal("260.00")


def test_statement_can_filter_within_one_day(
    repository, customer_with_accounts, funded_account, currency_stub,
):
    funded_account.deposit(Decimal("2"), at=datetime(2026, 12, 4, 8))
    transaction = funded_account.deposit(Decimal("3"), at=datetime(2026, 12, 4, 12))
    funded_account.withdraw(Decimal("1"), at=datetime(2026, 12, 4, 20))

    service = ReportService(repository, currency_stub)
    assert service.statement("d1", datetime(2026, 12, 4, 9), datetime(2026, 12, 4, 17)) == (transaction,)
    assert transaction.balance_after == Decimal("105")


def test_consolidated_balance_rounds_once_after_summing(repository, customer_with_accounts, currency_stub):
    for account_id in ("d1", "d2"):
        account = repository.get_account(account_id)
        if account.balance:
            account.withdraw(account.balance)
        account.deposit(Decimal("0.40"))

    service = ReportService(repository, currency_stub)
    assert service.total_balance("c1", " usd ") == Decimal("0.01")
