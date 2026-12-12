"""HTTP authentication adapter installed only in a copied disposable task6."""
import json
import os

import httpx
from fastapi.responses import JSONResponse


def install(app, service):
    previous_openapi = app.openapi
    def openapi():
        schema = previous_openapi()
        schema.setdefault("components", {}).setdefault("securitySchemes", {})["BearerJWT"] = {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
        schema["security"] = [{"BearerJWT": []}]
        for path, methods in schema.get("paths", {}).items():
            if path == "/health":
                for operation in methods.values():
                    if isinstance(operation, dict):
                        operation["security"] = []
        return schema
    app.openapi = openapi

    @app.middleware("http")
    async def authentication(request, call_next):
        path = request.url.path
        if path in {"/health", "/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}:
            return await call_next(request)
        if path == "/events":
            if request.headers.get("X-RK3-Service-Key") != os.environ["SERVICE_EVENT_KEY"]:
                return JSONResponse({"detail": "Internal service credentials required"}, status_code=401)
            return await call_next(request)
        async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
            try:
                response = await client.get(os.environ["DIRECTORY_URL"] + "/auth/verify", headers={"Authorization": request.headers.get("Authorization", "")})
            except httpx.RequestError:
                return JSONResponse({"detail": "Directory unavailable"}, status_code=503)
        if response.status_code != 200:
            return JSONResponse({"detail": "Invalid JWT"}, status_code=401)
        user = response.json()
        if service == "task" and path.startswith("/tasks"):
            parts = path.strip("/").split("/")
            if len(parts) >= 2:
                try:
                    task = request.app.state.tasks.get(int(parts[1]))
                except ValueError:
                    return JSONResponse({"detail": "Invalid task id"}, status_code=422)
                except Exception as error:
                    return JSONResponse({"detail": "Task unavailable"}, status_code=getattr(error, "status_code", 500))
                if user["role"] != "admin" and user["department"] not in (task.from_department, task.to_department):
                    return JSONResponse({"detail": "Different department"}, status_code=403)
            if request.method in {"POST", "PATCH", "PUT"}:
                try:
                    body = json.loads(await request.body())
                except (ValueError, TypeError):
                    body = None  # Preserve invalid bytes for FastAPI's validation.
                if isinstance(body, dict):
                    if path == "/tasks":
                        body["author"] = user["name"]
                    elif "actor" in body:
                        body["actor"] = user["name"]
                    request._body = json.dumps(body, ensure_ascii=False).encode()
                    request.scope["headers"] = [(k,v) for k,v in request.scope["headers"] if k.lower() != b"content-length"] + [(b"content-length", str(len(request._body)).encode())]
        response = await call_next(request)
        if service == "task" and path == "/tasks" and request.method == "GET" and response.status_code == 200 and user["role"] != "admin":
            body = b"".join([part async for part in response.body_iterator])
            data = json.loads(body)
            filtered = [task for task in data if user["department"] in (task["from_department"], task["to_department"])]
            return JSONResponse(filtered)
        return response
