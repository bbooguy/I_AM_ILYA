from abc import ABC, abstractmethod
from decimal import Decimal, ROUND_HALF_UP

from bank.exceptions import CurrencyServiceError
from bank.models.account import CENT, ZERO


class CurrencyAPI(ABC):
    @abstractmethod
    def get_rate(self, from_currency: str, to_currency: str) -> Decimal:
        """Вернуть цену единицы исходной валюты в целевой валюте."""


def convert(
    amount: Decimal, source: str, target: str, api: CurrencyAPI, *, round_result: bool = True,
) -> Decimal:
    source, target = source.strip().upper(), target.strip().upper()
    if source == target or amount == ZERO:
        return amount
    rate = api.get_rate(source, target)
    if not isinstance(rate, Decimal) or not rate.is_finite() or rate <= ZERO:
        raise CurrencyServiceError(f"Некорректный курс {source}/{target}")
    converted = amount * rate
    return converted.quantize(CENT, rounding=ROUND_HALF_UP) if round_result else converted
