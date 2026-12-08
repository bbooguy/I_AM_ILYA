import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request

from common.schemas import Name, TaskEvent
from notification_service.repositories import NotificationRepository
from notification_service.schemas import Notification
from notification_service.services import receive_event

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    repository = NotificationRepository(os.environ["NOTIFICATION_DATA_PATH"])
    repository.initialize()
    app.state.repository = repository
    log.setLevel(logging.INFO)
    yield


app = FastAPI(title="Notification Service", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/events", response_model=Notification, status_code=201)
def create_event(event: TaskEvent, request: Request):
    try:
        return receive_event(request.app.state.repository, event)
    except ValueError as error:
        raise HTTPException(422, "Некорректное событие для сервиса уведомлений") from error


@app.get("/notifications", response_model=list[Notification])
def list_notifications(request: Request, department: Name | None = None):
    return request.app.state.repository.get_all(department)


@app.post("/notifications/{notification_id}/read", response_model=Notification)
def read_notification(notification_id: int, request: Request):
    notification = request.app.state.repository.mark_read(notification_id)
    if notification is None:
        raise HTTPException(404, "Уведомление не найдено")
    return notification
