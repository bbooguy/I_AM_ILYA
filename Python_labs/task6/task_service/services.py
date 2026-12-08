import hashlib
import logging
from datetime import timedelta, timezone
from uuid import uuid4

import httpx

from common.schemas import EventAction, TaskEvent, now
from task_service.repositories import TaskRepository
from task_service.schemas import CommentCreate, Task, TaskCreate, TaskStatusChange, TaskTransfer, TaskUpdate

log = logging.getLogger(__name__)
TRANSITIONS = {
    "new": {"in_progress"},
    "in_progress": {"on_review", "rejected"},
    "on_review": {"done", "rejected"},
    "done": set(),
    "rejected": set(),
}
NOTIFY_ACTIONS = {"task_created", "status_changed", "task_transferred"}


class ServiceError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


class EventClient:
    def __init__(self, notification_url: str, audit_url: str, timeout: float):
        self.notification_url = notification_url
        self.audit_url = audit_url
        self.http = httpx.Client(timeout=timeout, trust_env=False)

    def send(self, url: str, event: TaskEvent) -> bool:
        try:
            self.http.post(f"{url}/events", json=event.model_dump(mode="json")).raise_for_status()
        except httpx.HTTPError as error:
            log.warning("Событие %s для задачи %s не доставлено в %s: %s",
                        event.action, event.task_id, url, error)
            return False
        return True

    def publish(self, event: TaskEvent) -> None:
        self.send(self.audit_url, event)
        if event.action in NOTIFY_ACTIONS:
            self.send(self.notification_url, event)

    def request(self, method: str, url: str, params: dict | None = None):
        try:
            response = self.http.request(method, url, params=params)
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 404:
                raise ServiceError(404, "Запись не найдена") from error
            raise ServiceError(502, "Не удалось получить данные сервиса") from error
        except httpx.RequestError as error:
            raise ServiceError(503, "Сервис временно недоступен") from error
        return response.json()


class TaskService:
    def __init__(
        self, repository: TaskRepository, events: EventClient, managers: dict[str, str],
        deadline_window_hours: float,
    ):
        self.repository = repository
        self.events = events
        self.managers = managers
        self.deadline_window = timedelta(hours=deadline_window_hours)

    def create(self, data: TaskCreate) -> Task:
        task = self.repository.add(data)
        self.publish("task_created", task.author, None, task)
        return task

    def get(self, task_id: int) -> Task:
        task = self.repository.get_by_id(task_id)
        if task is None:
            raise ServiceError(404, "Задача не найдена")
        return task

    def list(self, **filters) -> list[Task]:
        return self.repository.get_all(**filters)

    def update(self, task_id: int, data: TaskUpdate) -> Task:
        changes = data.model_dump(exclude_unset=True, exclude={"actor"})
        result = self.repository.update(task_id, lambda _: changes)
        return self.finish_update(result, "task_updated", data.actor)

    def change_status(self, task_id: int, data: TaskStatusChange) -> Task:
        def change(task: Task) -> dict:
            if data.status not in TRANSITIONS[task.status]:
                raise ServiceError(409, f"Переход {task.status} → {data.status} запрещён")
            if data.status == "done" and data.actor not in (
                task.author, self.managers.get(task.from_department)
            ):
                raise ServiceError(403, "Задачу может закрыть автор или менеджер отдела-инициатора")
            if data.status == "rejected" and data.comment is None:
                raise ServiceError(422, "Для отклонения укажите комментарий")
            return {"status": data.status}

        comment = (data.actor, data.comment) if data.comment is not None else None
        result = self.repository.update(task_id, change, comment=comment)
        return self.finish_update(result, "status_changed", data.actor)

    def transfer(self, task_id: int, data: TaskTransfer) -> Task:
        def change(task: Task) -> dict:
            if task.status in ("done", "rejected"):
                raise ServiceError(409, "Завершённую задачу нельзя передать")
            if task.to_department == data.to_department:
                raise ServiceError(409, "Выберите другой отдел")
            return {"to_department": data.to_department, "assignee": None, "status": "new"}

        result = self.repository.update(task_id, change)
        return self.finish_update(result, "task_transferred", data.actor)

    def comments(self, task_id: int):
        self.get(task_id)
        return self.repository.get_comments(task_id)

    def add_comment(self, task_id: int, data: CommentCreate):
        self.get(task_id)
        comment = self.repository.add_comment(task_id, data.actor, data.text)
        self.events.publish(TaskEvent(
            event_id=uuid4().hex, task_id=task_id, action="comment_added", actor=data.actor,
            new_value=comment.model_dump(mode="json"),
        ))
        return comment

    def finish_update(
        self, result: tuple[Task, Task] | None, action: EventAction, actor: str
    ) -> Task:
        if result is None:
            raise ServiceError(404, "Задача не найдена")
        before, after = result
        if before != after:
            self.publish(action, actor, before, after)
        return after

    def publish(self, action: EventAction, actor: str, before: Task | None, after: Task) -> None:
        self.events.publish(TaskEvent(
            event_id=uuid4().hex, task_id=after.id, action=action, actor=actor,
            old_value=before.model_dump(mode="json") if before else None,
            new_value=after.model_dump(mode="json"), timestamp=after.updated_at,
        ))

    def check_deadlines(self) -> None:
        start = now()
        for task in self.repository.get_due(start, start + self.deadline_window):
            deadline = task.deadline.astimezone(timezone.utc).isoformat()
            event_id = hashlib.sha256(f"deadline:{task.id}:{deadline}".encode()).hexdigest()
            event = TaskEvent(
                event_id=event_id, task_id=task.id, action="deadline_near", actor="system",
                new_value=task.model_dump(mode="json"),
            )
            if self.events.send(self.events.notification_url, event):
                self.repository.mark_deadline_notified(task)
