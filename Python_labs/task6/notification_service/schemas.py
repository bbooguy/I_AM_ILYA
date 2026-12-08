from pydantic import AwareDatetime, BaseModel

from common.schemas import EventAction, Name


class NotificationCreate(BaseModel):
    event_id: Name
    task_id: int
    department: Name
    recipient: Name | None = None
    action: EventAction
    text: str
    created_at: AwareDatetime


class Notification(NotificationCreate):
    id: int
    is_read: bool
