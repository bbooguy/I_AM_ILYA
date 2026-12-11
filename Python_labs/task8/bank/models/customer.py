import re
from dataclasses import dataclass, field


@dataclass
class Customer:
    customer_id: str
    full_name: str
    email: str
    account_ids: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.customer_id = self.customer_id.strip()
        self.full_name = self.full_name.strip()
        self.email = self.email.strip()
        if not self.customer_id:
            raise ValueError("Идентификатор клиента не может быть пустым")
        if not self.full_name:
            raise ValueError("Имя клиента не может быть пустым")
        if not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", self.email):
            raise ValueError(f"Некорректный email: {self.email}")
