class BankError(Exception):
    """Ошибка банковской операции."""


class InsufficientFundsError(BankError):
    pass


class InvalidAmountError(BankError):
    pass


class AccountFrozenError(BankError):
    pass


class AccountNotFoundError(BankError):
    pass


class DailyLimitExceededError(BankError):
    pass


class WithdrawalLimitError(BankError):
    pass


class CurrencyServiceError(BankError):
    pass
