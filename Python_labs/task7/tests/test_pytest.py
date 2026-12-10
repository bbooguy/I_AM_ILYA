from datetime import datetime
from unittest.mock import patch

import pytest
import requests

import text_utils


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("hello world", "Hello World", id="lowercase"),
        pytest.param("пРИВЕТ мИР", "Привет Мир", id="mixed-case"),
        pytest.param("", "", id="empty"),
        pytest.param("  привет\tмир\n", "Привет Мир", id="whitespace"),
    ],
)
def test_capitalize_words(text, expected):
    assert text_utils.capitalize_words(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("топот", True, id="simple"),
        pytest.param("А роза упала на лапу Азора!", True, id="phrase"),
        pytest.param("питон", False, id="non-palindrome"),
        pytest.param("", True, id="empty"),
        pytest.param("РаДаР", True, id="mixed-case"),
    ],
)
def test_is_palindrome(text, expected):
    assert text_utils.is_palindrome(text) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("кот кот дом", {"кот": 2, "дом": 1}, id="repeated-words"),
        pytest.param("КОТ, кот! Дом? ...", {"кот": 2, "дом": 1}, id="case-and-punctuation"),
        pytest.param("", {}, id="empty"),
    ],
)
def test_word_count(text, expected):
    assert text_utils.word_count(text) == expected


def test_word_count_rejects_number():
    with pytest.raises(TypeError, match="Ожидается строка"):
        text_utils.word_count(42)


def test_word_count_counts_repeated_words_in_long_text(long_text):
    counts = text_utils.word_count(long_text)

    assert counts["тесты"] == 3
    assert counts["код"] == 3
    assert counts["ошибки"] == 2


def test_long_text_is_not_palindrome(long_text):
    assert text_utils.is_palindrome(long_text) is False


@pytest.mark.parametrize(
    ("hour", "expected"),
    [
        pytest.param(11, "Доброе утро", id="morning"),
        pytest.param(12, "Добрый день", id="start-of-day"),
        pytest.param(17, "Добрый день", id="end-of-day"),
        pytest.param(18, "Добрый вечер", id="start-of-evening"),
    ],
)
def test_greeting(hour, expected):
    with patch("text_utils.datetime") as mock_datetime:
        mock_datetime.now.return_value = datetime(2026, 1, 1, hour)

        assert text_utils.greeting() == expected
        mock_datetime.now.assert_called_once_with()


@patch("text_utils.requests.get")
def test_get_quote_returns_text(mock_get):
    response = mock_get.return_value
    response.json.return_value = {"text": "Код проще менять, когда есть тесты."}

    assert text_utils.get_quote() == "Код проще менять, когда есть тесты."
    mock_get.assert_called_once_with("https://api.example.com/quote")
    response.raise_for_status.assert_called_once_with()
    response.json.assert_called_once_with()


@patch("text_utils.requests.get")
def test_get_quote_propagates_http_error(mock_get):
    response = mock_get.return_value
    response.raise_for_status.side_effect = requests.HTTPError("503 Service Unavailable")

    with pytest.raises(requests.HTTPError, match="503"):
        text_utils.get_quote()

    response.raise_for_status.assert_called_once_with()
    response.json.assert_not_called()
