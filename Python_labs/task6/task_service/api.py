import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from common.schemas import Name
from task_service.repositories import TaskRepository
from task_service.schemas import (
    Comment, CommentCreate, Priority, Status, Task, TaskCreate, TaskStatusChange,
    TaskTransfer, TaskUpdate,
)
from task_service.services import EventClient, ServiceError, TaskService

STATIC = Path(__file__).with_name("static")
log = logging.getLogger(__name__)


async def scan_deadlines(service: TaskService, stopped: asyncio.Event, interval: float) -> None:
    while not stopped.is_set():
        try:
            await asyncio.to_thread(service.check_deadlines)
        except Exception:
            log.exception("Не удалось проверить сроки задач")
        try:
            await asyncio.wait_for(stopped.wait(), timeout=interval)
        except TimeoutError:
            continue


@asynccontextmanager
async def lifespan(app: FastAPI):
    managers = json.loads(os.environ["DEPARTMENT_MANAGERS_JSON"])
    repository = TaskRepository(os.environ["TASK_DATA_PATH"])
    repository.initialize()
    interval = float(os.environ["DEADLINE_SCAN_SECONDS"])
    window = float(os.environ["DEADLINE_WINDOW_HOURS"])
    if interval <= 0 or window <= 0:
        raise ValueError("Deadline interval and window must be positive")
    events = EventClient(os.environ["NOTIFICATION_URL"], os.environ["AUDIT_URL"],
                         float(os.environ["EVENT_TIMEOUT_SECONDS"]))
    service = TaskService(repository, events, managers, window)
    app.state.tasks = service
    stopped = asyncio.Event()
    scan = asyncio.create_task(scan_deadlines(service, stopped, interval))
    try:
        yield
    finally:
        stopped.set()
        await scan
        events.http.close()


app = FastAPI(title="Task Service", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.exception_handler(ServiceError)
def handle_service_error(_: Request, error: ServiceError):
    return JSONResponse(status_code=error.status_code, content={"detail": str(error)})


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tasks", response_model=Task, status_code=201)
def create_task(data: TaskCreate, request: Request):
    return request.app.state.tasks.create(data)


@app.get("/tasks", response_model=list[Task])
def list_tasks(
    request: Request, department: Name | None = None, status: Status | None = None,
    priority: Priority | None = None, assignee: Name | None = None,
):
    return request.app.state.tasks.list(
        department=department, status=status, priority=priority, assignee=assignee
    )


@app.get("/tasks/{task_id}", response_model=Task)
def get_task(task_id: int, request: Request):
    return request.app.state.tasks.get(task_id)


@app.patch("/tasks/{task_id}", response_model=Task)
def update_task(task_id: int, data: TaskUpdate, request: Request):
    return request.app.state.tasks.update(task_id, data)


@app.patch("/tasks/{task_id}/status", response_model=Task)
def change_status(task_id: int, data: TaskStatusChange, request: Request):
    return request.app.state.tasks.change_status(task_id, data)


@app.post("/tasks/{task_id}/transfer", response_model=Task)
def transfer_task(task_id: int, data: TaskTransfer, request: Request):
    return request.app.state.tasks.transfer(task_id, data)


@app.get("/tasks/{task_id}/comments", response_model=list[Comment])
def list_comments(task_id: int, request: Request):
    return request.app.state.tasks.comments(task_id)


@app.post("/tasks/{task_id}/comments", response_model=Comment, status_code=201)
def add_comment(task_id: int, data: CommentCreate, request: Request):
    return request.app.state.tasks.add_comment(task_id, data)


@app.get("/workspace/notifications", include_in_schema=False)
def workspace_notifications(request: Request, department: Name | None = None):
    events = request.app.state.tasks.events
    params = {} if department is None else {"department": department}
    return events.request("GET", f"{events.notification_url}/notifications", params)


@app.post("/workspace/notifications/{notification_id}/read", include_in_schema=False)
def workspace_read(notification_id: int, request: Request):
    events = request.app.state.tasks.events
    return events.request("POST", f"{events.notification_url}/notifications/{notification_id}/read")


@app.get("/workspace/audit", include_in_schema=False)
def workspace_audit(request: Request, task_id: int | None = None, actor: Name | None = None):
    events = request.app.state.tasks.events
    params = {name: value for name, value in {"task_id": task_id, "actor": actor}.items()
              if value is not None}
    return events.request("GET", f"{events.audit_url}/audit", params)
