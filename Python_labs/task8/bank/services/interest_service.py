from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from bank.models.account import CENT, SavingsAccount
from bank.models.transaction import Transaction, TransactionType


class InterestService:
    def accrue_monthly(self, account: SavingsAccount, at: datetime) -> Transaction | None:
        if not isinstance(account, SavingsAccount):
            raise TypeError("Проценты начисляются только на накопительный счёт")
        with account.atomic():
            account._check_active()
            month = (at.year, at.month)
            if month in account._interest_months:
                return None
            interest = (account.balance * account.annual_rate / Decimal("12")).quantize(
                CENT, rounding=ROUND_HALF_UP
            )
            operation = account.deposit(interest, at=at, kind=TransactionType.INTEREST) if interest else None
            account._interest_months.add(month)
            return operation
