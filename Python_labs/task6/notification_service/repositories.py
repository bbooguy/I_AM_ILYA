from common.legacy import legacy_rows
from common.repositories import JsonRepository, next_id
from notification_service.schemas import Notification, NotificationCreate


class NotificationRepository(JsonRepository[list[dict]]):
    def initialize(self) -> None:
        self._initialize(lambda: [
            Notification.model_validate(row).model_dump(mode="json")
            for row in legacy_rows(self._path, "notifications")
        ])

    def add(self, data: NotificationCreate) -> tuple[Notification, bool]:
        with self._lock:
            items = self._read()
            existing = next((item for item in items if item["event_id"] == data.event_id), None)
            if existing is not None:
                return Notification.model_validate(existing), False
            notification = Notification(id=next_id(items), is_read=False, **data.model_dump())
            items.append(notification.model_dump(mode="json"))
            self._write(items)
            return notification, True

    def get_all(self, department: str | None) -> list[Notification]:
        with self._lock:
            items = self._read()
        return [
            Notification.model_validate(item) for item in reversed(items)
            if department is None or item["department"] == department
        ]

    def mark_read(self, notification_id: int) -> Notification | None:
        with self._lock:
            items = self._read()
            item = next((item for item in items if item["id"] == notification_id), None)
            if item is None:
                return None
            if not item["is_read"]:
                item["is_read"] = True
                self._write(items)
            return Notification.model_validate(item)
