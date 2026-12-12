"""Directory for an explicitly labelled isolated extension of the student's task6.

This is stand code. bankscope never imports it or reads its state.
Credentials below belong only to disposable demonstration accounts.
"""
import base64
import hashlib
import hmac
import json
import os
import time
from threading import RLock

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="RK3 disposable Directory")
LOCK = RLock()
KEY = os.environ["JWT_SIGNING_KEY"].encode()
USERS = {
    "author": {"name": "Автор РК3", "department": "Кредитный", "role": "employee"},
    "assignee": {"name": "Исполнитель РК3", "department": "Юридический", "role": "employee"},
    "outsider": {"name": "Чужой РК3", "department": "Операционный", "role": "employee"},
    "admin": {"name": "Администратор РК3", "department": "Кредитный", "role": "admin"},
    "employee": {"name": "Отзываемый РК3", "department": "Кредитный", "role": "employee"},
}
for user in USERS.values():
    user["is_active"] = True


def segment(value):
    return base64.urlsafe_b64encode(json.dumps(value, separators=(",", ":")).encode()).decode().rstrip("=")


def issue(login, ttl):
    issued = int(time.time())
    content = segment({"alg": "HS256", "typ": "JWT"}) + "." + segment({
        "sub": login, "iss": "rk3-directory", "iat": issued, "exp": issued + ttl})
    signature = base64.urlsafe_b64encode(hmac.new(KEY, content.encode(), hashlib.sha256).digest()).decode().rstrip("=")
    return content + "." + signature


def identity(authorization):
    try:
        scheme, token = authorization.split(" ")
        if scheme.lower() != "bearer":
            raise ValueError()
        head, body, signature = token.split(".")
        header = json.loads(base64.urlsafe_b64decode(head + "=="))
        expected = base64.urlsafe_b64encode(hmac.new(KEY, (head + "." + body).encode(), hashlib.sha256).digest()).decode().rstrip("=")
        if header.get("alg") != "HS256" or not hmac.compare_digest(signature, expected):
            raise ValueError()
        claims = json.loads(base64.urlsafe_b64decode(body + "=="))
        if claims["iss"] != "rk3-directory" or claims["exp"] <= time.time():
            raise ValueError()
        with LOCK:
            user = dict(USERS[claims["sub"]])
        if os.environ.get("ENFORCE_ACTIVE", "false") == "true" and not user["is_active"]:
            raise ValueError()
        return {"login": claims["sub"], **user}
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(401, "Invalid credentials") from None


class Login(BaseModel):
    login: str
    password: str
    ttl_seconds: int = Field(default=3600, ge=2, le=3600)


class UpdateEmployee(BaseModel):
    is_active: bool


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/auth/login")
def login(data: Login):
    with LOCK:
        user = USERS.get(data.login)
        allowed = user and user["is_active"] and hmac.compare_digest(data.password, "rk3-demo-only")
    if not allowed:
        raise HTTPException(401, "Invalid credentials")
    return {"access_token": issue(data.login, data.ttl_seconds), "token_type": "bearer"}


@app.get("/auth/verify")
def verify(authorization: str = Header(default="")):
    return identity(authorization)


@app.get("/departments")
def departments(authorization: str = Header(default="")):
    identity(authorization)
    return sorted({user["department"] for user in USERS.values()})


@app.get("/employees")
def employees(authorization: str = Header(default="")):
    if identity(authorization)["role"] != "admin":
        raise HTTPException(403)
    return [{"login": name, **user} for name, user in USERS.items()]


@app.patch("/employees/{login}")
def update_employee(login: str, data: UpdateEmployee, authorization: str = Header(default="")):
    if identity(authorization)["role"] != "admin":
        raise HTTPException(403)
    with LOCK:
        if login not in USERS:
            raise HTTPException(404)
        USERS[login]["is_active"] = data.is_active
        return {"login": login, **USERS[login]}
