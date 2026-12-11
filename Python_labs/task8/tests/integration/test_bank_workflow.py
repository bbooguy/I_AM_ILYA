from datetime import date
from decimal import Decimal

import pytest

from bank.exceptions import AccountFrozenError, AccountNotFoundError, WithdrawalLimitError
from bank.models.account import CreditAccount, DebitAccount, SavingsAccount
from bank.models.customer import Customer
from bank.models.transaction import TransactionType
from bank.services.account_service import AccountService
from bank.services.interest_service import InterestService
from bank.services.report_service import ReportService
from bank.services.transfer_service import TransferService

pytestmark = pytest.mark.integration


def test_three_accounts_transfers_interest_and_statement(repository, clock, currency_stub):
    client = Customer("c1", "Елена Орлова", "elena@example.org")
    other = Customer("c2", "Сергей Орлов", "sergey@example.org")
    repository.add_customer(client)
    repository.add_customer(other)
    accounts = AccountService(repository)
    debit = accounts.open_account(DebitAccount("d1", "c1", clock=clock))
    savings = accounts.open_account(SavingsAccount("s1", "c1", clock=clock))
    credit = accounts.open_account(CreditAccount(
        "cr1", "c1", credit_limit=Decimal("200"), clock=clock,
    ))
    usd = accounts.open_account(DebitAccount("d2", "c2", "USD", clock=clock))

    debit.deposit(Decimal("1000"))
    credit.withdraw(Decimal("100"))
    transfers = TransferService(repository, currency_stub, clock=clock)
    transfers.transfer("d1", "s1", Decimal("500"))
    transfers.transfer("d1", "d2", Decimal("100"))
    InterestService().accrue_monthly(savings, clock())

    reports = ReportService(repository, currency_stub)
    assert reports.total_balance("c1", "RUB") == Decimal("805.00")
    assert reports.total_balance("c2", "USD") == Decimal("1.30")
    statement = reports.statement("s1", date(2026, 12, 1), date(2026, 12, 31))
    assert [(item.kind, item.amount) for item in statement] == [
        (TransactionType.TRANSFER_IN, Decimal("500")),
        (TransactionType.INTEREST, Decimal("5.00")),
    ]
    assert (debit.balance, savings.balance, credit.balance, usd.balance) == (
        Decimal("400"), Decimal("505.00"), Decimal("-100"), Decimal("1.30"),
    )


def test_frozen_recipient_does_not_consume_savings_withdrawal_and_can_be_closed(
    repository, clock, currency_stub,
):
    repository.add_customer(Customer("c1", "Елена Орлова", "elena@example.org"))
    accounts = AccountService(repository)
    savings = accounts.open_account(SavingsAccount("s1", "c1", clock=clock))
    recipient = accounts.open_account(DebitAccount("d1", "c1", clock=clock))
    savings.deposit(Decimal("100"))
    transfers = TransferService(repository, currency_stub, clock=clock)
    accounts.freeze_account("d1")
    with pytest.raises(AccountFrozenError, match="Счёт d1 заблокирован"):
        transfers.transfer("s1", "d1", Decimal("10"))

    accounts.unfreeze_account("d1")
    for _ in range(3):
        transfers.transfer("s1", "d1", Decimal("10"))
    with pytest.raises(WithdrawalLimitError, match="Исчерпан лимит снятий по счёту s1"):
        transfers.transfer("s1", "d1", Decimal("10"))
    assert (savings.balance, recipient.balance) == (Decimal("70"), Decimal("30"))
    assert repository.transferred_on("c1", clock().date()) == Decimal("30")

    recipient.withdraw(Decimal("30"))
    accounts.close_account("d1")
    with pytest.raises(AccountNotFoundError, match="Счёт d1 закрыт"):
        recipient.deposit(Decimal("1"))
    assert ReportService(repository, currency_stub).total_balance("c1") == Decimal("70.00")
