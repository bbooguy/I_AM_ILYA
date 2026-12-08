import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from audit_service.repositories import AuditRepository
from audit_service.schemas import AuditRecord
from audit_service.services import AuditService
from common.schemas import Name, TaskEvent


@asynccontextmanager
async def lifespan(app: FastAPI):
    repository = AuditRepository(os.environ["AUDIT_DATA_PATH"])
    repository.initialize()
    app.state.audit = AuditService(repository)
    yield


app = FastAPI(title="Audit Service", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/events", response_model=AuditRecord, status_code=201)
def record_event(event: TaskEvent, request: Request):
    return request.app.state.audit.record(event)


@app.get("/audit", response_model=list[AuditRecord])
def list_audit(request: Request, task_id: int | None = None, actor: Name | None = None):
    return request.app.state.audit.list(task_id, actor)
