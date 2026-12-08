from common.schemas import TaskEvent


class AuditRecord(TaskEvent):
    id: int
