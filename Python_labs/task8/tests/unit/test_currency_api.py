from decimal import Decimal
from unittest.mock import create_autospec

import pytest

from bank.exceptions import CurrencyServiceError
from bank.external.currency_api import CurrencyAPI, convert


def test_convert_uses_rate_from_stub(currency_stub):
    assert convert(Decimal("2"), "RUB", "USD", currency_stub) == Decimal("0.03")


def test_same_currency_and_zero_bypass_rate_lookup():
    api = create_autospec(CurrencyAPI, instance=True)
    assert convert(Decimal("2"), "RUB", "RUB", api) == Decimal("2")
    assert convert(Decimal("0"), "RUB", "USD", api) == Decimal("0")
    api.get_rate.assert_not_called()


@pytest.mark.parametrize("invalid", [Decimal("0"), Decimal("Infinity"), 0.1])
def test_convert_rejects_invalid_rate(invalid):
    api = create_autospec(CurrencyAPI, instance=True)
    api.get_rate.return_value = invalid
    with pytest.raises(CurrencyServiceError, match="Некорректный курс RUB/USD"):
        convert(Decimal("2"), "RUB", "USD", api)


def test_currency_api_cannot_be_instantiated_directly():
    with pytest.raises(TypeError, match="get_rate"):
        CurrencyAPI()
