from datetime import date, datetime, time
from decimal import Decimal, ROUND_HALF_UP

from bank.external.currency_api import CurrencyAPI, convert
from bank.models.account import CENT, ZERO
from bank.models.transaction import Transaction
from bank.repositories.memory_repo import MemoryRepository


class ReportService:
    def __init__(self, repository: MemoryRepository, currency_api: CurrencyAPI):
        self._repository = repository
        self._currency_api = currency_api

    def statement(self, account_id: str, start: date, end: date) -> tuple[Transaction, ...]:
        start_at = start if isinstance(start, datetime) else datetime.combine(start, time.min)
        end_at = end if isinstance(end, datetime) else datetime.combine(end, time.max)
        if start_at > end_at:
            raise ValueError("Начало периода позже окончания")
        account = self._repository.get_account(account_id)
        return tuple(sorted(
            (item for item in account.get_history() if start_at <= item.at <= end_at),
            key=lambda item: item.at,
        ))

    def total_balance(self, customer_id: str, currency: str = "RUB") -> Decimal:
        with self._repository.lock:
            total = sum(
                (
                    convert(
                        account.balance, account.currency, currency, self._currency_api, round_result=False,
                    )
                    for account in self._repository.accounts_for(customer_id)
                ),
                ZERO,
            )
            return total.quantize(CENT, rounding=ROUND_HALF_UP)
