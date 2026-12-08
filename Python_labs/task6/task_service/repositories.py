from collections.abc import Callable
from datetime import datetime

from common.legacy import legacy_rows
from common.repositories import JsonRepository, next_id
from common.schemas import now
from task_service.schemas import Comment, Task, TaskCreate

TaskDocument = dict[str, list[dict]]


def append_comment(
    comments: list[dict], task_id: int, author: str, text: str, created_at: datetime
) -> Comment:
    comment = Comment(
        id=next_id(comments), task_id=task_id, author=author, text=text, created_at=created_at
    )
    comments.append(comment.model_dump(mode="json"))
    return comment


class TaskRepository(JsonRepository[TaskDocument]):
    def initialize(self) -> None:
        self._initialize(lambda: {
            "tasks": legacy_rows(self._path, "tasks"),
            "comments": legacy_rows(self._path, "comments"),
            "deadline_notices": legacy_rows(self._path, "deadline_notices", order_by_id=False),
        })

    def add(self, data: TaskCreate) -> Task:
        with self._lock:
            document = self._read()
            tasks = document["tasks"]
            timestamp = now()
            task = Task(
                id=next_id(tasks), status="new", created_at=timestamp,
                updated_at=timestamp, **data.model_dump(),
            )
            tasks.append(task.model_dump(mode="json"))
            self._write(document)
            return task

    def get_by_id(self, task_id: int) -> Task | None:
        with self._lock:
            row = next((task for task in self._read()["tasks"] if task["id"] == task_id), None)
        return Task.model_validate(row) if row is not None else None

    def get_all(
        self, *, department: str | None, status: str | None, priority: str | None,
        assignee: str | None,
    ) -> list[Task]:
        with self._lock:
            tasks = self._read()["tasks"]
        return [
            Task.model_validate(task) for task in reversed(tasks)
            if (department is None or department in (task["from_department"], task["to_department"]))
            and (status is None or task["status"] == status)
            and (priority is None or task["priority"] == priority)
            and (assignee is None or task["assignee"] == assignee)
        ]

    def update(
        self, task_id: int, change: Callable[[Task], dict], *, comment: tuple[str, str] | None = None
    ) -> tuple[Task, Task] | None:
        with self._lock:
            document = self._read()
            tasks = document["tasks"]
            index = next((index for index, task in enumerate(tasks) if task["id"] == task_id), None)
            if index is None:
                return None
            before = Task.model_validate(tasks[index])
            changes = change(before)
            if all(getattr(before, field) == value for field, value in changes.items()):
                return before, before
            after = before.model_copy(update={**changes, "updated_at": now()})
            tasks[index] = after.model_dump(mode="json")
            if comment is not None:
                append_comment(document["comments"], task_id, *comment, after.updated_at)
            self._write(document)
            return before, after

    def add_comment(self, task_id: int, author: str, text: str) -> Comment:
        with self._lock:
            document = self._read()
            comment = append_comment(document["comments"], task_id, author, text, now())
            self._write(document)
            return comment

    def get_comments(self, task_id: int) -> list[Comment]:
        with self._lock:
            rows = self._read()["comments"]
        return [Comment.model_validate(row) for row in rows if row["task_id"] == task_id]

    def get_due(self, start: datetime, end: datetime) -> list[Task]:
        with self._lock:
            document = self._read()
        sent = {
            (row["task_id"], datetime.fromisoformat(row["deadline"]))
            for row in document["deadline_notices"]
        }
        active = (
            Task.model_validate(row) for row in document["tasks"]
            if row["deadline"] is not None and row["status"] not in ("done", "rejected")
        )
        return [
            task for task in active
            if start < task.deadline <= end and (task.id, task.deadline) not in sent
        ]

    def mark_deadline_notified(self, task: Task) -> None:
        if task.deadline is None:
            return
        with self._lock:
            document = self._read()
            document["deadline_notices"].append({
                "task_id": task.id, "deadline": task.deadline.isoformat(),
            })
            self._write(document)
