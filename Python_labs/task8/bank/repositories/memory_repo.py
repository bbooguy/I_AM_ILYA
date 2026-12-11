from datetime import date
from decimal import Decimal
from threading import RLock

from bank.exceptions import AccountNotFoundError
from bank.models.account import Account, ZERO
from bank.models.customer import Customer


class MemoryRepository:
    def __init__(self):
        self._customers: dict[str, Customer] = {}
        self._accounts: dict[str, Account] = {}
        self._transferred: dict[tuple[str, date], Decimal] = {}
        self.lock = RLock()

    def add_customer(self, customer: Customer) -> None:
        with self.lock:
            if customer.customer_id in self._customers:
                raise ValueError(f"Клиент {customer.customer_id} уже существует")
            self._customers[customer.customer_id] = customer

    def get_customer(self, customer_id: str) -> Customer:
        with self.lock:
            return self._customers[customer_id]

    def add_account(self, account: Account) -> Account:
        with self.lock:
            customer = self.get_customer(account.owner_id)
            if account.account_id in self._accounts:
                raise ValueError(f"Счёт {account.account_id} уже существует")
            self._accounts[account.account_id] = account
            customer.account_ids.append(account.account_id)
            return account

    def get_account(self, account_id: str) -> Account:
        with self.lock:
            try:
                return self._accounts[account_id]
            except KeyError:
                raise AccountNotFoundError(f"Счёт {account_id} не найден") from None

    def remove_account(self, account_id: str) -> None:
        with self.lock:
            account = self.get_account(account_id)
            self.get_customer(account.owner_id).account_ids.remove(account_id)
            del self._accounts[account_id]

    def accounts_for(self, customer_id: str) -> tuple[Account, ...]:
        with self.lock:
            return tuple(self.get_account(key) for key in self.get_customer(customer_id).account_ids)

    def transferred_on(self, customer_id: str, day: date) -> Decimal:
        with self.lock:
            return self._transferred.get((customer_id, day), ZERO)

    def record_transfer(self, customer_id: str, day: date, spent: Decimal) -> None:
        with self.lock:
            self._transferred[(customer_id, day)] = spent
