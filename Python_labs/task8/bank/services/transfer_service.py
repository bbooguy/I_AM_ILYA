from collections.abc import Callable, Mapping
from datetime import datetime
from decimal import Decimal

from bank.exceptions import CurrencyServiceError, DailyLimitExceededError
from bank.external.currency_api import CurrencyAPI, convert
from bank.models.account import validate_amount, validate_positive_decimal
from bank.models.transaction import Transaction, TransactionType
from bank.repositories.memory_repo import MemoryRepository


class TransferService:
    def __init__(
        self,
        repository: MemoryRepository,
        currency_api: CurrencyAPI,
        *,
        clock: Callable[[], datetime] = datetime.now,
        daily_limit: Decimal = Decimal("100000"),
        limit_rates: Mapping[str, Decimal] | None = None,
    ):
        validate_amount(daily_limit)
        self._repository = repository
        self._currency_api = currency_api
        self._clock = clock
        self._daily_limit = daily_limit
        self._limit_rates = dict(
            {"RUB": Decimal("1"), "USD": Decimal("90"), "EUR": Decimal("100")}
            if limit_rates is None
            else limit_rates
        )
        for rate in self._limit_rates.values():
            validate_positive_decimal(rate)

    def transfer(self, sender_id: str, recipient_id: str, amount: Decimal) -> tuple[Transaction, Transaction]:
        if sender_id == recipient_id:
            raise ValueError("Счета отправителя и получателя должны различаться")
        validate_amount(amount)
        with self._repository.lock:
            sender = self._repository.get_account(sender_id)
            recipient = self._repository.get_account(recipient_id)
            with sender.atomic(), recipient.atomic():
                sender._check_active()
                recipient._check_active()
                when = self._clock()
                day = when.date()
                prior = self._repository.transferred_on(sender.owner_id, day)
                try:
                    limit_rate = self._limit_rates[sender.currency]
                except KeyError:
                    raise CurrencyServiceError(f"Не задан курс для лимита: {sender.currency}") from None
                total = prior + amount * limit_rate
                if total > self._daily_limit:
                    raise DailyLimitExceededError(f"Дневной лимит клиента {sender.owner_id} превышен")
                received = convert(amount, sender.currency, recipient.currency, self._currency_api)
                validate_amount(received)
                debit = sender.withdraw(
                    amount, at=when, kind=TransactionType.TRANSFER_OUT,
                    related_account_id=recipient.account_id,
                )
                credit = recipient.deposit(
                    received, at=when, kind=TransactionType.TRANSFER_IN,
                    related_account_id=sender.account_id,
                )
                self._repository.record_transfer(sender.owner_id, day, total)
                return debit, credit
