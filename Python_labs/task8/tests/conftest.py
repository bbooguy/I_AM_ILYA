from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

import pytest

from bank.external.currency_api import CurrencyAPI
from bank.models.account import DebitAccount
from bank.models.customer import Customer
from bank.repositories.memory_repo import MemoryRepository


@dataclass
class FixedClock:
    current: datetime

    def __call__(self) -> datetime:
        return self.current


class FixedCurrencyAPI(CurrencyAPI):
    def get_rate(self, from_currency: str, to_currency: str) -> Decimal:
        return {
            ("RUB", "USD"): Decimal("0.013"),
            ("USD", "RUB"): Decimal("80"),
        }[from_currency, to_currency]


@pytest.fixture(scope="module")
def currency_stub():
    return FixedCurrencyAPI()


@pytest.fixture
def clock():
    return FixedClock(datetime(2026, 12, 31, 12))


@pytest.fixture
def repository():
    return MemoryRepository()


@pytest.fixture
def funded_account(clock):
    account = DebitAccount("d1", "c1", clock=clock)
    account.deposit(Decimal("100"))
    return account


@pytest.fixture
def customer_with_accounts(repository, funded_account, clock):
    customer = Customer("c1", "Анна Сергеева", "anna@example.org")
    repository.add_customer(customer)
    repository.add_account(funded_account)
    repository.add_account(DebitAccount("d2", customer.customer_id, clock=clock))
    return customer
