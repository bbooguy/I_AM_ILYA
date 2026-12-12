def run(ctx):
    rule = ctx.config.get("deactivation")
    if not rule or "employee" not in ctx.tokens:
        ctx.add(10, "policy.revocation", "SKIP", "Отзыв ранее выданного токена",
                "Нет Directory, учётной записи или маршрута деактивации")
        return
    def deactivate():
        before = ctx.call("task", "GET", ctx.path("tasks"), role="employee")
        if before.status_code != 200:
            raise ValueError("Employee token did not work before deactivation")
        response = ctx.call(rule["service"], rule["method"], rule["path"],
                            role="admin", json=rule["body"])
        if response.status_code not in (200, 204):
            raise ValueError("Deactivation precondition failed")
        response = ctx.call("task", "GET", ctx.path("tasks"), role="employee")
        status = "PASS" if response.status_code in (401, 403) else (
            "POLICY_FAIL" if 200 <= response.status_code < 300 else "ERROR")
        ctx.add(10, "policy.revocation", status, "Старый JWT получает 401/403", {"before": before.status_code, "after": response.status_code})
    ctx.case(10, "policy.revocation", "Проверка усиленной политики", deactivate, mutates=True)
