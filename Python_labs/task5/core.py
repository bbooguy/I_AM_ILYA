from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol, Callable
from uuid import uuid4


class Rejected(ValueError):
    pass


class Repository(Protocol):
    def load(self) -> dict: ...
    def save(self, state: dict) -> None: ...


class AccountsAPI(Protocol):
    def get(self, account_id: str, owned: bool = False) -> dict: ...
    def post(self, event: str, operation: dict, changes: dict) -> None: ...


class BankModule(Protocol):
    def initialize(self, ctx: "ModuleContext") -> None: ...


class EventBus:
    def __init__(self):
        self.handlers = {}

    def subscribe(self, event, handler):
        self.handlers.setdefault(event, []).append(handler)

    def publish(self, event, payload):
        for handler in self.handlers.get(event, ()):
            handler(payload)
        for handler in self.handlers.get("*", ()):
            handler(event, payload)


@dataclass
class ModuleContext:
    config: dict
    registry: dict = field(default_factory=dict)
    commands: dict[str, Callable] = field(default_factory=dict)
    bus: EventBus = field(default_factory=EventBus)
    session: dict = field(default_factory=dict)
    state: dict = field(default_factory=dict)

    def user(self):
        if not self.session:
            raise Rejected("Сначала войдите в систему.")
        return self.session

    def save(self):
        self.registry[Repository].save(self.state)


def now():
    return datetime.now(timezone.utc).isoformat()


def operation(**fields):
    return dict(operation_id=uuid4().hex, ts=now(), **fields)


def amount(value):
    from decimal import Decimal, InvalidOperation
    try:
        number = Decimal(value)
        if not number.is_finite() or not 0 < number <= 1_000_000_000:
            raise Rejected("Сумма должна быть положительной и не больше миллиарда.")
        cents = number * 100
        if cents != cents.to_integral_value():
            raise Rejected("Укажите максимум два десятичных знака.")
        return int(cents)
    except InvalidOperation as exc:
        raise Rejected("Неверная сумма.") from exc


def money(cents):
    from decimal import Decimal
    return f"{Decimal(cents) / 100:.2f}"
