from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from bank.models.transaction import Transaction, TransactionType


def test_transaction_keeps_date_type_amount_and_status(clock):
    transaction = Transaction(clock(), TransactionType.DEPOSIT, Decimal("3.50"))
    assert (transaction.at, transaction.kind, transaction.amount, transaction.status) == (
        clock(), TransactionType.DEPOSIT, Decimal("3.50"), "completed",
    )
    with pytest.raises(FrozenInstanceError):
        transaction.amount = Decimal("5")
