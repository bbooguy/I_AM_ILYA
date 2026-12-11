from bank.models.account import Account
from bank.repositories.memory_repo import MemoryRepository


class AccountService:
    def __init__(self, repository: MemoryRepository):
        self._repository = repository

    def open_account(self, account: Account) -> Account:
        return self._repository.add_account(account)

    def close_account(self, account_id: str) -> None:
        with self._repository.lock:
            account = self._repository.get_account(account_id)
            with account.atomic():
                account._close()
                self._repository.remove_account(account_id)

    def freeze_account(self, account_id: str) -> None:
        self._set_frozen(account_id, True)

    def unfreeze_account(self, account_id: str) -> None:
        self._set_frozen(account_id, False)

    def _set_frozen(self, account_id: str, is_frozen: bool) -> None:
        with self._repository.lock:
            account = self._repository.get_account(account_id)
            with account.atomic():
                account.is_frozen = is_frozen
