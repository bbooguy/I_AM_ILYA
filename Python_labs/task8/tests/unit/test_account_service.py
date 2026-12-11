from decimal import Decimal

import pytest

from bank.exceptions import AccountFrozenError, AccountNotFoundError
from bank.models.account import DebitAccount
from bank.services.account_service import AccountService


def test_lifecycle_of_empty_account(repository, customer_with_accounts):
    service = AccountService(repository)
    account = service.open_account(DebitAccount("d3", "c1"))
    assert "d3" in customer_with_accounts.account_ids
    service.freeze_account("d3")
    with pytest.raises(AccountFrozenError, match="Счёт d3 заблокирован"):
        account.deposit(Decimal("1"))
    service.unfreeze_account("d3")
    service.close_account("d3")
    assert "d3" not in customer_with_accounts.account_ids
    with pytest.raises(AccountNotFoundError, match="Счёт d3 не найден"):
        repository.get_account("d3")


def test_close_rejects_nonempty_account(repository, customer_with_accounts):
    service = AccountService(repository)
    with pytest.raises(ValueError, match="Счёт d1 должен иметь нулевой баланс"):
        service.close_account("d1")
    assert repository.get_account("d1").balance == Decimal("100")


@pytest.mark.parametrize("operation", ["deposit", "withdraw", "get_history"])
def test_saved_reference_cannot_operate_on_closed_account(repository, customer_with_accounts, operation):
    account = repository.get_account("d2")
    AccountService(repository).close_account("d2")
    args = () if operation == "get_history" else (Decimal("1"),)
    with pytest.raises(AccountNotFoundError, match="Счёт d2 закрыт"):
        getattr(account, operation)(*args)
