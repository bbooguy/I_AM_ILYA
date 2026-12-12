from bankscope.analysis.results import snapshot


def run(ctx):
    for rule in ctx.config.get("access_matrix", []):
        name = rule["check"]
        if rule.get("expected") is None:
            ctx.add(3, name, "SKIP", "Уточнить право роли", "Оракул не задан")
            continue
        def check(rule=rule):
            task = ctx.create()
            if rule.get("operation") == "create":
                ctx.add(3, rule["check"], "PASS", "Автор может создать задачу",
                        {"task_id": task["id"]})
                return
            for status in rule.get("prepare", []):
                if ctx.change(task["id"], status).status_code != 200:
                    raise ValueError("Access precondition failed")
            before = ctx.get_task(task["id"])
            body = {**rule.get("body", {})}
            body["actor"] = ctx.config["actors"][rule["role"]]
            response = ctx.call("task", rule["method"],
                                ctx.path(rule["path"], task_id=task["id"]),
                                role=rule["role"], json=body)
            good = response.status_code in rule["expected"]
            after = ctx.get_task(task["id"])
            if response.status_code >= 400:
                good &= snapshot(before) == snapshot(after)
            if rule.get("no_body_leak"):
                good &= task["title"] not in response.text
            ctx.add(3, rule["check"], "PASS" if good else "FAIL", str(rule["expected"]),
                    response.status_code, {"before": before, "after": after, "body": response.text[:500]},
                    "Проверять роль и принадлежность объекта по JWT, не доверять actor из тела запроса.")
        ctx.case(3, name, str(rule["expected"]), check, mutates=True)

    def idor():
        task = ctx.create()
        response = ctx.call("task", "GET", ctx.path("task", task_id=task["id"]), role="outsider")
        good = response.status_code in (403, 404) and task["title"] not in response.text
        ctx.add(3, "access.idor", "PASS" if good else "FAIL", "Чужой отдел получает 403/404 без утечки",
                {"status": response.status_code, "title_leaked": task["title"] in response.text},
                recommendation="Связывать текущего пользователя с отделом и объектом.")
    ctx.case(3, "access.idor", "Чужой отдел не читает задачу", idor, mutates=True)
