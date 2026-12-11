from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum


class TransactionType(str, Enum):
    DEPOSIT = "deposit"
    WITHDRAWAL = "withdrawal"
    TRANSFER_IN = "transfer_in"
    TRANSFER_OUT = "transfer_out"
    INTEREST = "interest"


@dataclass(frozen=True)
class Transaction:
    at: datetime
    kind: TransactionType
    amount: Decimal
    status: str = "completed"
    balance_after: Decimal | None = None
    related_account_id: str | None = None
