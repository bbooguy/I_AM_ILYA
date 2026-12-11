import pytest

from bank.exceptions import AccountNotFoundError
from bank.models.account import DebitAccount


def test_missing_account_has_specific_error(repository):
    with pytest.raises(AccountNotFoundError, match="Счёт missing не найден"):
        repository.get_account("missing")


def test_duplicate_ids_leave_repository_unchanged(repository, customer_with_accounts):
    with pytest.raises(ValueError, match="Клиент c1 уже существует"):
        repository.add_customer(customer_with_accounts)
    with pytest.raises(ValueError, match="Счёт d1 уже существует"):
        repository.add_account(DebitAccount("d1", "c1"))
    assert customer_with_accounts.account_ids == ["d1", "d2"]
    assert tuple(account.account_id for account in repository.accounts_for("c1")) == ("d1", "d2")
