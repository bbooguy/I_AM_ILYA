import pytest

from bank.models.customer import Customer


def test_customer_starts_with_an_independent_account_list():
    first = Customer("c1", "Анна Сергеева", "anna@example.org")
    second = Customer("c2", "Иван Сергеев", "ivan@example.org")
    first.account_ids.append("first")
    assert second.account_ids == []


@pytest.mark.parametrize("email", ["anna", "ann a@example.org", "anna@example", "anna@@example.org"])
def test_invalid_customer_email(email):
    with pytest.raises(ValueError, match="Некорректный email"):
        Customer("c1", "Анна Сергеева", email)


@pytest.mark.parametrize(
    ("customer_id", "name", "message"),
    [
        ("", "Мария", "Идентификатор клиента не может быть пустым"),
        ("   ", "Мария", "Идентификатор клиента не может быть пустым"),
        ("client-17", "", "Имя клиента не может быть пустым"),
        ("client-17", "   ", "Имя клиента не может быть пустым"),
    ],
)
def test_customer_reports_which_required_field_is_missing(customer_id, name, message):
    with pytest.raises(ValueError, match=message):
        Customer(customer_id, name, "maria@example.org")


def test_customer_removes_outer_whitespace():
    customer = Customer("  client-17 ", " Мария  Белова ", " maria@example.org ")

    assert customer.customer_id == "client-17"
    assert customer.full_name == "Мария  Белова"
    assert customer.email == "maria@example.org"
