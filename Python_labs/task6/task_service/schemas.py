from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints, model_validator

from common.schemas import Name

Priority = Literal["low", "medium", "high", "critical"]
Status = Literal["new", "in_progress", "on_review", "done", "rejected"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
CommentText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaskCreate(Input):
    title: Title
    description: Description = ""
    from_department: Name
    to_department: Name
    assignee: Name | None = None
    priority: Priority = "medium"
    deadline: AwareDatetime | None = None
    author: Name


class TaskUpdate(Input):
    actor: Name
    title: Title | None = None
    description: Description | None = None
    priority: Priority | None = None
    assignee: Name | None = None
    deadline: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_fields(self):
        for field in ("title", "description", "priority"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class TaskStatusChange(Input):
    status: Status
    actor: Name
    comment: CommentText | None = None


class TaskTransfer(Input):
    to_department: Name
    actor: Name


class CommentCreate(Input):
    actor: Name
    text: CommentText


class Task(TaskCreate):
    id: int
    status: Status
    created_at: AwareDatetime
    updated_at: AwareDatetime


class Comment(BaseModel):
    id: int
    task_id: int
    author: Name
    text: CommentText
    created_at: AwareDatetime
