from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from threading import RLock

from bank.exceptions import (
    AccountFrozenError,
    AccountNotFoundError,
    InsufficientFundsError,
    InvalidAmountError,
    WithdrawalLimitError,
)
from bank.models.transaction import Transaction, TransactionType

ZERO = Decimal("0")
CENT = Decimal("0.01")


def validate_positive_decimal(amount: Decimal) -> None:
    if not isinstance(amount, Decimal) or not amount.is_finite() or amount <= ZERO:
        raise InvalidAmountError("Сумма должна быть положительным конечным Decimal")


def validate_amount(amount: Decimal) -> None:
    validate_positive_decimal(amount)
    parts = amount.as_tuple()
    if parts.exponent < -2 and any(parts.digits[parts.exponent + 2:]):
        raise InvalidAmountError("Сумма должна быть кратна одной копейке")


class Account(ABC):
    def __init__(
        self,
        account_id: str,
        owner_id: str,
        currency: str = "RUB",
        *,
        clock: Callable[[], datetime] = datetime.now,
    ):
        self.account_id = account_id
        self.owner_id = owner_id
        self.currency = currency.strip().upper()
        if len(self.currency) != 3 or not self.currency.isascii() or not self.currency.isalpha():
            raise ValueError(f"Некорректный код валюты: {currency}")
        self.is_frozen = False
        self._closed = False
        self._balance = ZERO
        self._history: list[Transaction] = []
        self._clock = clock
        self._lock = RLock()

    @property
    def balance(self) -> Decimal:
        with self._lock:
            return self._balance

    def _check_active(self) -> None:
        if self._closed:
            raise AccountNotFoundError(f"Счёт {self.account_id} закрыт")
        if self.is_frozen:
            raise AccountFrozenError(f"Счёт {self.account_id} заблокирован")

    def _close(self) -> None:
        self._check_active()
        if self._balance != ZERO:
            raise ValueError(f"Счёт {self.account_id} должен иметь нулевой баланс")
        self._closed = True

    def get_history(self) -> tuple[Transaction, ...]:
        with self._lock:
            self._check_active()
            return tuple(self._history)

    def deposit(
        self,
        amount: Decimal,
        *,
        at: datetime | None = None,
        kind: TransactionType = TransactionType.DEPOSIT,
        related_account_id: str | None = None,
    ) -> Transaction:
        with self._lock:
            self._check_active()
            validate_amount(amount)
            return self._post(at or self._clock(), kind, amount, self._balance + amount, related_account_id)

    def withdraw(
        self,
        amount: Decimal,
        *,
        at: datetime | None = None,
        kind: TransactionType = TransactionType.WITHDRAWAL,
        related_account_id: str | None = None,
    ) -> Transaction:
        with self._lock:
            self._check_active()
            validate_amount(amount)
            when = at or self._clock()
            self._check_withdrawal(amount, when)
            return self._post(when, kind, amount, self._balance - amount, related_account_id)

    def _post(
        self,
        when: datetime,
        kind: TransactionType,
        amount: Decimal,
        new_balance: Decimal,
        related_account_id: str | None,
    ) -> Transaction:
        operation = Transaction(
            when, kind, amount, balance_after=new_balance, related_account_id=related_account_id,
        )
        self._history.append(operation)
        self._balance = new_balance
        return operation

    @abstractmethod
    def _check_withdrawal(self, amount: Decimal, at: datetime) -> None:
        """Проверить правила списания для типа счёта."""

    @contextmanager
    def atomic(self) -> Iterator[None]:
        with self._lock:
            balance, history_size, closed = self._balance, len(self._history), self._closed
            try:
                yield
            except BaseException:
                self._balance = balance
                self._closed = closed
                del self._history[history_size:]
                raise


class DebitAccount(Account):
    def _check_withdrawal(self, amount: Decimal, at: datetime) -> None:
        if amount > self._balance:
            raise InsufficientFundsError(f"Недостаточно средств на счёте {self.account_id}")


class SavingsAccount(DebitAccount):
    def __init__(
        self,
        account_id: str,
        owner_id: str,
        currency: str = "RUB",
        *,
        annual_rate: Decimal = Decimal("0.12"),
        clock: Callable[[], datetime] = datetime.now,
    ):
        super().__init__(account_id, owner_id, currency, clock=clock)
        if not isinstance(annual_rate, Decimal) or not annual_rate.is_finite():
            raise ValueError("Годовая ставка должна быть конечным Decimal")
        if not ZERO <= annual_rate <= Decimal("1"):
            raise ValueError("Годовая ставка должна быть в диапазоне от 0 до 1")
        self.annual_rate = annual_rate
        self._interest_months: set[tuple[int, int]] = set()

    def _check_withdrawal(self, amount: Decimal, at: datetime) -> None:
        super()._check_withdrawal(amount, at)
        withdrawals = sum(
            operation.kind in (TransactionType.WITHDRAWAL, TransactionType.TRANSFER_OUT)
            and (operation.at.year, operation.at.month) == (at.year, at.month)
            for operation in self._history
        )
        if withdrawals >= 3:
            raise WithdrawalLimitError(f"Исчерпан лимит снятий по счёту {self.account_id}")


class CreditAccount(Account):
    def __init__(
        self,
        account_id: str,
        owner_id: str,
        currency: str = "RUB",
        *,
        credit_limit: Decimal,
        clock: Callable[[], datetime] = datetime.now,
    ):
        super().__init__(account_id, owner_id, currency, clock=clock)
        validate_amount(credit_limit)
        self.credit_limit = credit_limit

    def _check_withdrawal(self, amount: Decimal, at: datetime) -> None:
        if self._balance - amount < -self.credit_limit:
            raise InsufficientFundsError(f"Превышен кредитный лимит счёта {self.account_id}")
