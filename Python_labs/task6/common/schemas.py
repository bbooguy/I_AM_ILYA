from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
EventAction = Literal[
    "task_created", "task_updated", "status_changed", "task_transferred",
    "comment_added", "deadline_near",
]


def now() -> datetime:
    return datetime.now(timezone.utc)


class TaskEvent(BaseModel):
    event_id: Name
    task_id: int = Field(gt=0)
    action: EventAction
    actor: Name
    old_value: dict | None = None
    new_value: dict
    timestamp: AwareDatetime = Field(default_factory=now)
