import time
from datetime import datetime, timezone

from bankscope.analysis.results import Result
from bankscope.transport.client import TransportError


class MissingRoleToken(Exception):
    pass


class Context:
    def __init__(self, config, client, confirmed=False):
        self.config = config
        self.client = client
        self.confirmed = confirmed
        self.results = []
        self.openapi = {}
        self.tokens = {}
        self.secrets = [account.get("password", "") for account in config.get("accounts", {}).values()]
        self.started = datetime.now(timezone.utc).isoformat()

    def add(self, module, check, status, expected, actual, evidence=None, recommendation=""):
        self.results.append(Result(module, check, status, expected, actual, evidence or {}, recommendation))

    def case(self, module, check, expected, action, *, mutates=False):
        if mutates and not self.confirmed:
            self.add(module, check, "SKIP", expected, "Нет --confirm-disposable-db")
            return
        try:
            action()
        except MissingRoleToken as error:
            self.add(module, check, "SKIP", expected, str(error))
        except Exception as error:
            message = str(error) if isinstance(error, TransportError) else type(error).__name__
            self.add(module, check, "ERROR", expected, message)

    def call(self, service, method, path, *, role="author", **kwargs):
        # Every write, including the independent transport guard, requires confirmation.
        if method.upper() not in ("GET", "HEAD", "OPTIONS") and not self.confirmed:
            raise ValueError("Write request without disposable database confirmation")
        token = self.role_token(service, path, role)
        return self.client.request(service, method, path, token=token, **kwargs)[0]

    def role_token(self, service, path, role="author"):
        public = {self.config["paths"].get(name) for name in ("health", "openapi", "login")}
        if self.config.get("authentication_required") and path not in public and role not in self.tokens:
            raise MissingRoleToken(f"Нет проверенного JWT роли {role}; анонимная подмена запрещена")
        return self.tokens.get(role)

    def path(self, name, **values):
        return self.config["paths"][name].format(**values)

    def create(self):
        from bankscope.generators.payloads import task_payload
        payload = task_payload(self.config["task_template"])
        response = self.call("task", "POST", self.path("tasks"), json=payload)
        if response.status_code not in (200, 201):
            raise ValueError(f"Fixture creation failed: HTTP {response.status_code}")
        return response.json()

    def get_task(self, task_id):
        response = self.call("task", "GET", self.path("task", task_id=task_id))
        if response.status_code != 200:
            raise ValueError("Task read failed")
        return response.json()

    def change(self, task_id, status, *, role="author", comment=True):
        body = {"status": status, **self.config.get("status_body", {})}
        if comment and status == "rejected":
            body["comment"] = "rk3 rejection"
        return self.call("task", "PATCH", self.path("status", task_id=task_id), role=role, json=body)

    def wait_events(self, task_id, action, count=1, *, audit_required=True):
        expires = time.monotonic() + self.config.get("event_timeout", 4)
        notifications, audit = [], []
        first_seen = None
        while True:
            nr = self.call("notification", "GET", self.path("notifications"),
                           params={"department": self.config["task_template"]["to_department"]})
            ar = self.call("audit", "GET", self.path("audit"), params={"task_id": task_id})
            if nr.status_code != 200 or ar.status_code != 200:
                raise ValueError("Event list not readable")
            notifications = [n for n in nr.json() if n.get("task_id") == task_id and n.get("action") == action]
            audit = [a for a in ar.json() if a.get("task_id") == task_id and a.get("action") == action]
            current = time.monotonic()
            ready = len(notifications) >= count and (not audit_required or len(audit) >= count)
            if ready and first_seen is None:
                first_seen = current
            settle = self.config.get("event_settle_seconds", .2)
            if current >= expires or (ready and current - first_seen >= settle):
                return notifications, audit
            time.sleep(self.config.get("poll_interval", .1))
