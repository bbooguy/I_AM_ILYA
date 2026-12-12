import copy
from datetime import datetime, timezone
import json
from pathlib import Path

import httpx
import pytest

from bankscope.generators.payloads import TRANSITIONS
from bankscope.scenarios.context import Context
from bankscope.transport.client import Client


class HTTPStand:
    """Тестовая заглушка внешнего HTTP API для проверки самого аудитора."""

    def __init__(self):
        self.tasks = {}
        self.audit = []
        self.notifications = []
        self.clock = 0

    def event(self, task, action, before=None):
        item = {"id": len(self.audit) + 1, "task_id": task["id"], "action": action,
                "actor": task["author"], "timestamp": datetime.now(timezone.utc).isoformat(), "old_value": before,
                "new_value": copy.deepcopy(task)}
        self.audit.append(item)
        self.notifications.append({**item, "department": task["to_department"], "is_read": False})

    def handle(self, request):
        path = request.url.path
        method = request.method
        params = dict(request.url.params)
        def response(code, body):
            return httpx.Response(code, json=copy.deepcopy(body))

        if path == "/health":
            return response(200, {"status": "ok"})
        if path == "/openapi.json":
            paths = {
                "/tasks": {"get": {}, "post": {}}, "/tasks/{task_id}": {"get": {}, "patch": {}},
                "/tasks/{task_id}/status": {"patch": {}}, "/tasks/{task_id}/transfer": {"post": {}},
                "/tasks/{task_id}/comments": {"get": {}, "post": {}}, "/health": {"get": {}},
                "/notifications": {"get": {}}, "/audit": {"get": {}}, "/events": {"post": {}},
                "/notifications/{notification_id}/read": {"post": {}},
            }
            return response(200, {"paths": paths})
        if path == "/auth/login":
            data = json.loads(request.content)
            return response(200, {"access_token": "a-valid-test-token"}) if data["password"] == "correct" else response(401, {})
        if path == "/audit":
            result = self.audit
            if "task_id" in params:
                result = [a for a in result if a["task_id"] == int(params["task_id"])]
            if "actor" in params:
                result = [a for a in result if a["actor"] == params["actor"]]
            return response(200, result)
        if path == "/notifications":
            result = self.notifications
            if "department" in params:
                result = [a for a in result if a["department"] == params["department"]]
            return response(200, result)
        if path.startswith("/notifications/"):
            item = next(n for n in self.notifications if n["id"] == int(path.split("/")[2]))
            item["is_read"] = True
            return response(200, item)
        if method == "POST" and path == "/tasks":
            try:
                data = json.loads(request.content)
            except ValueError:
                return response(422, {})
            if not isinstance(data.get("title"), str) or not 1 <= len(data["title"]) <= 200:
                return response(422, {})
            if data.get("priority") not in ("low", "medium", "high", "critical"):
                return response(422, {})
            if not isinstance(data.get("deadline"), str) or data["deadline"] == "2026-13-45":
                return response(422, {})
            if not isinstance(data.get("to_department"), str) or not data["to_department"]:
                return response(422, {})
            self.clock += 1
            task = {**data, "id": len(self.tasks) + 1, "status": "new", "updated_at": str(self.clock)}
            self.tasks[task["id"]] = task
            self.event(task, "task_created")
            return response(201, task)
        if path == "/tasks":
            items = list(self.tasks.values())
            for key, value in params.items():
                if key == "department":
                    items = [item for item in items if value in (item["from_department"], item["to_department"])]
                else:
                    items = [item for item in items if item.get(key) == value]
            return response(200, items)
        task_id = int(path.split("/")[2])
        task = self.tasks[task_id]
        if method == "GET":
            return response(200, task)
        data = json.loads(request.content)
        if path.endswith("/status"):
            status = data["status"]
            if status not in TRANSITIONS[task["status"]]:
                return response(409, {})
            if status == "done" and data.get("actor") != task["author"]:
                return response(403, {})
            if status == "rejected" and not data.get("comment"):
                return response(422, {})
            before = copy.deepcopy(task)
            task["status"] = status
            self.clock += 1
            task["updated_at"] = str(self.clock)
            self.event(task, "status_changed", before)
        elif path.endswith("/transfer"):
            if task["status"] in ("done", "rejected"):
                return response(409, {})
            task.update(to_department=data["to_department"], assignee=None, status="new")
        else:
            task.update({k: v for k, v in data.items() if k != "actor"})
            self.event(task, "deadline_near")
        return response(200, task)


@pytest.fixture
def config():
    result = json.loads(Path("config/stand.json").read_text())
    result["event_settle_seconds"] = 0
    result["event_timeout"] = .01
    result["poll_interval"] = .001
    return result


@pytest.fixture
def stand():
    return HTTPStand()


@pytest.fixture
def ctx(config, stand):
    client = Client(config["services"], transport=httpx.MockTransport(stand.handle))
    context = Context(config, client, confirmed=True)
    yield context
    client.close()
