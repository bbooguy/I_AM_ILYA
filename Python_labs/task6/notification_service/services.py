import logging

from typing import Annotated

from pydantic import BaseModel, StringConstraints

from common.schemas import Name, TaskEvent
from notification_service.repositories import NotificationRepository
from notification_service.schemas import Notification, NotificationCreate

log = logging.getLogger(__name__)
MESSAGES = {
    "task_created": "Новая задача",
    "status_changed": "Статус изменён",
    "deadline_near": "Приближается срок",
    "task_transferred": "Задача передана в ваш отдел",
}


class NotificationTarget(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    to_department: Name
    assignee: Name | None = None


def receive_event(repository: NotificationRepository, event: TaskEvent) -> Notification:
    label = MESSAGES.get(event.action)
    if label is None:
        raise ValueError("Тип события не поддерживается")
    target = NotificationTarget.model_validate(event.new_value)
    notification, created = repository.add(NotificationCreate(
        event_id=event.event_id,
        task_id=event.task_id,
        department=target.to_department,
        recipient=target.assignee,
        action=event.action,
        text=f"{label} · №{event.task_id} «{target.title}»",
        created_at=event.timestamp,
    ))
    if created:
        log.info("Уведомление %s для %s: %s", notification.id,
                 notification.recipient or notification.department, notification.text)
    return notification
