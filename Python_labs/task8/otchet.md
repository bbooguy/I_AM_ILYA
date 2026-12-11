# ДЗ № 8 · Протокол проверки банка

Работа проверяет правила банковских счетов и согласованность операций в памяти. В этом отчёте каждый сценарий связан с исходником теста и фрагментом вывода. [Условие преподавателя](https://github.com/Kulikova-A18/python-iu8-13M-2026-2027/blob/main/dz-8.md)

## Сколько можно списать

- **Дебетовый счёт.** При остатке 100 рублей списание 100 разрешено, а 100,01 вызывает ошибку.
- **Накопительный счёт.** В декабре разрешены три списания, включая исходящие переводы. Четвёртое отклоняется. Первое списание января проходит.
- **Кредитный счёт.** При нулевом балансе и лимите 100 рублей можно списать 100 и получить остаток −100 рублей. Списание 100,01 отклоняется.

При создании клиента удаляются пробелы по краям ID, имени и email. Пустые ID и имя вызывают отдельные ошибки с указанием поля. Затем проверяется формат email. Внутренние пробелы в имени сохраняются. Операции принимают положительный `Decimal`, кратный копейке. Например, `1.010` допустимо, а `1.001` вызывает ошибку. Заблокированный счёт отклоняет операции. Закрытие разрешено при нулевом остатке, а использовать закрытый счёт через ранее полученный объект нельзя.

[Тесты счетов](tests/unit/test_account.py) проверяют эти границы. В [проверке жизненного цикла](tests/unit/test_account_service.py) тесты отдельно используют сохранённую ссылку на счёт после закрытия.

## Что происходит, когда зачисление падает

В эксперименте отправитель успевает списать деньги. Подменённый `deposit()` получателя выбрасывает ошибку в одном из двух мест: до записи операции или после неё. В обоих случаях [тест перевода](tests/unit/test_transfer_service.py) сверяет баланс и историю обоих счетов, проверяет остаток дневного лимита и повторяет тот же перевод успешно.

```mermaid
stateDiagram-v2
    state "Лимит и курс проверены" as Ready
    state "Средства списаны" as Debited
    state "Зачисление завершено" as Credited
    state "Оба счёта восстановлены" as Restored
    state "Дневной лимит обновлён" as Counted

    [*] --> Ready
    Ready --> Debited
    Debited --> Credited: получатель принял средства
    Debited --> Restored: ошибка зачисления
    Credited --> Counted
    Restored --> [*]
    Counted --> [*]
```

Дневной лимит общий для клиента. В наших настройках перевод 1 USD расходует 90 рублей лимита. Для самого зачисления используется курс из `CurrencyAPI`. Например, 2 RUB по курсу 0,013 дают 0,03 USD после округления до цента. При совпадении валют запрос курса не выполняется.

```bash
python -m pytest -v -m "not integration"
```

```text
tests/unit/test_account.py::test_debit_boundary[exact-balance] PASSED    [ 12%]
tests/unit/test_account.py::test_debit_boundary[over-by-cent] PASSED     [ 13%]
tests/unit/test_account.py::test_credit_boundary[exact-limit] PASSED     [ 15%]
tests/unit/test_account.py::test_credit_boundary[over-by-cent] PASSED    [ 16%]
tests/unit/test_account_service.py::test_saved_reference_cannot_operate_on_closed_account[deposit] PASSED [ 39%]
tests/unit/test_account_service.py::test_saved_reference_cannot_operate_on_closed_account[withdraw] PASSED [ 41%]
tests/unit/test_account_service.py::test_saved_reference_cannot_operate_on_closed_account[get_history] PASSED [ 42%]
tests/unit/test_interest_service.py::test_interest_cannot_be_accrued_on_debit_account PASSED [ 72%]
tests/unit/test_transfer_service.py::test_deposit_failure_rolls_back_balances_history_and_limit[False] PASSED [ 89%]
tests/unit/test_transfer_service.py::test_deposit_failure_rolls_back_balances_history_and_limit[True] PASSED [ 90%]

======================= 73 passed, 2 deselected in 1.45s =======================
```

![Модульные тесты и откат](screenshots/01-unit.png)

## Как проверить выписку и сводный баланс

Первый [сквозной тест](tests/integration/test_bank_workflow.py) запускает всю цепочку. Из 1000 рублей на дебетовом счёте отправляются 500 рублей на накопительный счёт и 100 рублей другому клиенту. У первого клиента остаются 400 рублей на дебетовом счёте, 505 на накопительном после начисления 5 рублей и долг 100 рублей по кредитному счёту. Сводный остаток равен **805 RUB**. На счёте второго клиента после конвертации **1,30 USD**. В выписке накопительного счёта две записи: входящий перевод и проценты.

Второй сквозной тест переводит деньги на заблокированный счёт. Отказ не расходует месячную квоту снятий. После разблокировки проходят три перевода, четвёртый отклоняется. Затем тест выводит деньги со счёта получателя и закрывает его.

Выписка умеет выбирать операции за целые дни и внутри дня. Сводный остаток округляется после сложения пересчитанных сумм. Например, два остатка по 0,40 RUB при курсе 0,013 дают 0,0104 USD и округляются до 0,01 USD.

```bash
python -m pytest -v -m integration
```

```text
tests/integration/test_bank_workflow.py::test_three_accounts_transfers_interest_and_statement PASSED [ 50%]
tests/integration/test_bank_workflow.py::test_frozen_recipient_does_not_consume_savings_withdrawal_and_can_be_closed PASSED [100%]

======================= 2 passed, 73 deselected in 0.79s =======================
```

![Два сквозных сценария](screenshots/02-integration.png)

## Где меняется время

В [тестах процентов](tests/unit/test_interest_service.py) годовая ставка делится на 12. При остатке 1000 рублей и ставке 12% результат равен 10 рублям. За обработанный месяц второй расчёт пропускается даже после нулевого результата. Тесты лимитов переводят управляемые часы с 31 декабря на 1 января и проверяют отдельно смену дневного лимита и месячной квоты.

## Проверки на разных последовательностях

Первый тест Hypothesis генерирует пополнения и допустимые снятия. После каждого шага остаток сравнивается с суммой операций. Второй меняет исходные остатки и сумму перевода, затем сравнивает остатки обоих счетов и их сумму до и после перевода. Для счетов в одной валюте этот тест также проверяет отсутствие запроса курса.

```bash
python -m pytest -v --hypothesis-show-statistics tests/unit/test_bank_properties.py
```

```text
tests/unit/test_bank_properties.py::test_balance_matches_running_sum_of_valid_operations:
    - 100 passing, 0 failing, and 0 invalid test cases
tests/unit/test_bank_properties.py::test_same_currency_transfer_preserves_combined_balance:
    - 100 passing, 0 failing, and 0 invalid test cases

============================== 2 passed in 0.64s ===============================
```

![Сколько примеров проверил Hypothesis](screenshots/04-hypothesis.png)

## Покрытие пакета

Прогон ниже создаёт HTML со строками исходного кода. `format_coverage.py` строит навигацию по модулям на основе тех же измерений. Для просмотра откройте [карту покрытия](coverage_task8/index.html) из локальной копии проекта. Из карты доступны подробные страницы генератора.

```bash
python -m pytest --cov=bank --cov-branch --cov-report=term-missing --cov-report=html:coverage_task8 --cov-fail-under=90
python format_coverage.py
```

```text
Name                                Stmts   Miss Branch BrPart  Cover   Missing
-------------------------------------------------------------------------------
bank/__init__.py                        0      0      0      0   100%
bank/exceptions.py                     15      0      0      0   100%
bank/external/__init__.py               0      0      0      0   100%
bank/external/currency_api.py          16      0      4      0   100%
bank/models/__init__.py                 0      0      0      0   100%
bank/models/account.py                105      0     22      0   100%
bank/models/customer.py                15      0      6      0   100%
bank/models/transaction.py             15      0      0      0   100%
bank/repositories/__init__.py           0      0      0      0   100%
bank/repositories/memory_repo.py       48      0      4      0   100%
bank/services/__init__.py               0      0      0      0   100%
bank/services/account_service.py       22      0      0      0   100%
bank/services/interest_service.py      17      0      4      0   100%
bank/services/report_service.py        21      0      2      0   100%
bank/services/transfer_service.py      44      0      6      0   100%
-------------------------------------------------------------------------------
TOTAL                                 318      0     48      0   100%
Coverage HTML written to dir coverage_task8
Required test coverage of 90% reached. Total coverage: 100.00%
============================== 75 passed in 1.62s ==============================
```

![Вывод pytest-cov](screenshots/03-coverage.png)

## Проверка интерфейса HTML-покрытия

Проверка выполнена в браузере на локальной копии HTML-отчёта. Ниже зафиксированы действия и полученные состояния страницы.

### Открытие карты модулей

На начальной странице видны группы модулей, 318 исполненных строк и 48 пройденных ветвей. Переход «Таблица coverage.py» открывает список файлов с фильтром.

![Карта модулей после открытия отчёта](screenshots/05-coverage-overview-checked.jpg)

### Поиск одного файла

В поле фильтра введено `account.py`. В списке остался `bank/models/account.py`. Итоговая строка пересчиталась для этой выборки: 105 инструкций и 22 ветви.

![Фильтр оставил только account.py](screenshots/06-coverage-filter-checked.jpg)

### Скрытие полностью покрытых элементов

При заполненном фильтре включён `hide covered`. Файл исчез из списка, страница показала `No items found using the specified filter.`. После снятия флажка файл снова появился. Это ожидаемое поведение для полностью покрытого файла.

![Включённый hide covered скрывает найденный файл](screenshots/07-coverage-hide-checked.jpg)

### Переход к коду и подсветка

По ссылке файла открыт исходник. Кнопка `105 run` переключает подсветку выполненных строк. На странице доступны также показатели пропущенных, исключённых и частично выполненных строк.

![Исходник счёта с подсветкой выполнения](screenshots/08-coverage-source-checked.jpg)

### Поиск метода и переход на его строку

Во вкладке `Functions` в фильтр введено `withdraw`. В результатах появились `Account.withdraw` и методы проверки списания разных счетов.

![Поиск методов списания во вкладке Functions](screenshots/09-coverage-functions-checked.jpg)

По ссылке `Account.withdraw` выполнен переход к строке 89. В адресе страницы появился якорь `#t89`, а номер строки выделен. Так можно перейти от сводного показателя к конкретному участку реализации.

![Переход к строке метода withdraw](screenshots/10-coverage-method-checked.jpg)

## Указатель по требованиям

1. **Модульные проверки** — файлы по моделям, репозиторию, интерфейсу и сервисам в [tests/unit](tests/unit).
2. **Фикстуры** — [conftest.py](tests/conftest.py). Смысл областей видимости разобран в [README](README.md#от-чего-зависят-проверки).
3. **Граничные суммы** — [параметризованные тесты счетов](tests/unit/test_account.py).
4. **Семь исключений задания** — тип и сообщение сверяются в тестах [счетов](tests/unit/test_account.py), [репозитория](tests/unit/test_memory_repo.py) и [переводов](tests/unit/test_transfer_service.py).
5. **Заглушка и mock** — [фикстуры курса](tests/conftest.py) и [проверки вызовов](tests/unit/test_transfer_service.py).
6. **Откат при ошибке зачисления** — [проверки обоих счетов](tests/unit/test_transfer_service.py).
7. **Время** — смена месяца в [тесте накопительного счёта](tests/unit/test_account.py), смена суток в [тесте перевода](tests/unit/test_transfer_service.py) и явная дата в [тестах начисления процентов](tests/unit/test_interest_service.py).
8. **Сквозные операции** — [два интеграционных сценария](tests/integration/test_bank_workflow.py).
9. **Маркер интеграции** — [pytest.ini](pytest.ini) и команды разделения прогонов в [README](README.md#как-запустить).
10. **Порог покрытия и HTML** — таблица вывода выше и [отчёт по файлам](coverage_task8/files.html).

Текстовые фрагменты взяты из фактических запусков. Изображения собраны из того же вывода.
