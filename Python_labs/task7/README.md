# Лабораторная работа № 7. Тестирование Python

В проекте собраны тесты для модуля `text_utils.py` на `unittest` и `pytest`.

## Установка на macOS

В корне проекта выполните команды. Понадобится Python 3.10 или новее.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Запуск тестов

Только тесты `unittest` для `is_palindrome`:

```bash
python -m unittest discover -s tests -p test_unittest.py -v
```

Все тесты, включая `unittest`, с проверкой порога покрытия 90%:

```bash
python -m pytest -v --cov=text_utils --cov-branch --cov-report=term-missing --cov-fail-under=90
```

Описание реализации и этапы TDD приведены в [отчёте](otchet.md). Вывод последнего прогона сохранён в [coverage.txt](coverage.txt).
