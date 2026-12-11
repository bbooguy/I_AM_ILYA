from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock

from hypothesis import given, settings, strategies as st

from bank.external.currency_api import CurrencyAPI
from bank.models.account import DebitAccount
from bank.models.customer import Customer
from bank.repositories.memory_repo import MemoryRepository
from bank.services.transfer_service import TransferService

CENT = Decimal("0.01")


@st.composite
def valid_account_operations(draw):
    count = draw(st.integers(min_value=1, max_value=20))
    operations = []
    remaining_cents = 0

    deposits = st.integers(min_value=1, max_value=1000)
    for _ in range(count):
        amounts = deposits
        if remaining_cents:
            withdrawals = st.integers(min_value=-remaining_cents, max_value=-1)
            amounts = st.one_of(deposits, withdrawals)
        delta_cents = draw(amounts)
        operations.append(delta_cents)
        remaining_cents += delta_cents

    return operations


@settings(derandomize=True)
@given(operations=valid_account_operations())
def test_balance_matches_running_sum_of_valid_operations(operations):
    account = DebitAccount("debit", "client")
    expected = Decimal("0")

    for delta_cents in operations:
        delta = delta_cents * CENT
        if delta > 0:
            account.deposit(delta)
        else:
            account.withdraw(-delta)
        expected += delta
        assert account.balance == expected


@st.composite
def funded_transfer(draw):
    sender_cents = draw(st.integers(min_value=1, max_value=1_000_000))
    recipient_cents = draw(st.integers(min_value=0, max_value=1_000_000))
    transfer_cents = draw(st.integers(min_value=1, max_value=sender_cents))
    return sender_cents * CENT, recipient_cents * CENT, transfer_cents * CENT


@settings(derandomize=True)
@given(amounts=funded_transfer())
def test_same_currency_transfer_preserves_combined_balance(amounts):
    initial_sender, initial_recipient, amount = amounts
    repository = MemoryRepository()
    repository.add_customer(Customer("c1", "Анна", "anna@example.org"))
    repository.add_customer(Customer("c2", "Иван", "ivan@example.org"))
    sender = repository.add_account(DebitAccount("sender", "c1"))
    recipient = repository.add_account(DebitAccount("recipient", "c2"))
    sender.deposit(initial_sender)
    if initial_recipient:
        recipient.deposit(initial_recipient)

    api = Mock(spec=CurrencyAPI)
    service = TransferService(repository, api, clock=lambda: datetime(2026, 12, 31))
    service.transfer("sender", "recipient", amount)

    assert sender.balance == initial_sender - amount
    assert recipient.balance == initial_recipient + amount
    assert sender.balance + recipient.balance == initial_sender + initial_recipient
    api.get_rate.assert_not_called()
