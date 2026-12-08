from audit_service.repositories import AuditRepository
from audit_service.schemas import AuditRecord
from common.schemas import TaskEvent


class AuditService:
    def __init__(self, repository: AuditRepository):
        self.repository = repository

    def record(self, event: TaskEvent) -> AuditRecord:
        return self.repository.add(event)

    def list(self, task_id: int | None, actor: str | None) -> list[AuditRecord]:
        return self.repository.get_all(task_id, actor)
