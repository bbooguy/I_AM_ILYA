from bankscope.analysis.results import http_status


def run(ctx):
    if "directory" not in ctx.config["services"]:
        ctx.add(1, "contract.directory", "FAIL", "Directory с входом JWT, отделами и сотрудниками",
                "Сервис отсутствует в фактическом составе стенда",
                recommendation="Согласовать состав стенда с ДЗ №6 и подключить Directory.")
    for service in ctx.config["services"]:
        def health(service=service):
            response, elapsed = ctx.client.request(service, "GET", ctx.path("health"))
            ctx.add(1, f"health.{service}", "PASS" if response.status_code == 200 and response.json().get("status") == "ok" else "FAIL",
                    "200, JSON status=ok", {"status": response.status_code, "elapsed_ms": elapsed},
                    {"status": response.json()},
                    "Проверить запуск сервиса и маршрут health.")
        ctx.case(1, f"health.{service}", "Сервис готов", health)

        def contract(service=service):
            response = ctx.call(service, "GET", ctx.path("openapi"))
            if response.status_code != 200:
                ctx.add(1, f"openapi.{service}", "FAIL", "OpenAPI доступен", response.status_code)
                return
            schema = response.json()
            ctx.openapi[service] = schema
            required = ctx.config["required_routes"].get(service, {})
            missing = [f"{method.upper()} {path}" for path, methods in required.items()
                       for method in methods if method not in schema.get("paths", {}).get(path, {})]
            ctx.add(1, f"openapi.{service}", "FAIL" if missing else "PASS",
                    "Обязательные маршруты присутствуют", {"missing": missing},
                    {"routes": {p: sorted(v) for p, v in schema["paths"].items()}})
        ctx.case(1, f"openapi.{service}", "Доступен OpenAPI", contract)

    def immutable():
        paths = ctx.openapi.get("audit", {}).get("paths", {})
        if not paths:
            raise ValueError("Нет схемы аудита")
        invalid = [f"{method} {path}" for path, operations in paths.items()
                   if path.startswith(ctx.path("audit"))
                   for method in operations if method in {"patch", "put", "delete"}]
        ctx.add(8, "audit.append_only", "FAIL" if invalid else "PASS",
                "У журнала нет PUT/PATCH/DELETE", invalid)
    ctx.case(8, "audit.append_only", "Журнал только для чтения", immutable)
