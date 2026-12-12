from bankscope.analysis.results import snapshot
from bankscope.generators.payloads import PATHS_TO_STATE, STATES, TRANSITIONS


def prepare(ctx, state):
    task = ctx.create()
    for target in PATHS_TO_STATE[state]:
        response = ctx.change(task["id"], target)
        if response.status_code != 200:
            raise ValueError(f"Cannot prepare state {state}")
    return task["id"]


def run(ctx):
    for source in STATES:
        for target in STATES:
            label = f"state.{source}.{target}"
            def check(source=source, target=target, label=label):
                task_id = prepare(ctx, source)
                before = ctx.get_task(task_id)
                response = ctx.change(task_id, target)
                after = ctx.get_task(task_id)
                allowed = target in TRANSITIONS[source]
                good = response.status_code == 200 and after["status"] == target if allowed else (
                    400 <= response.status_code < 500 and snapshot(before) == snapshot(after))
                ctx.add(5, label, "PASS" if good else "FAIL",
                        "2xx и новый статус" if allowed else "4xx и неизменный объект",
                        response.status_code, {"before": before, "after": after},
                        "Применять граф переходов атомарно до записи изменений.")
                if not allowed:
                    ctx.add(6, "integrity." + label, "PASS" if snapshot(before) == snapshot(after) else "FAIL",
                            "Все поля снимка сохранены", {"before": snapshot(before), "after": snapshot(after)})
            ctx.case(5, label, "Граф переходов", check, mutates=True)

    for source in ("in_progress", "on_review"):
        def reject(source=source):
            task_id = prepare(ctx, source)
            before = ctx.get_task(task_id)
            response = ctx.change(task_id, "rejected", comment=False)
            good = 400 <= response.status_code < 500 and snapshot(before) == snapshot(ctx.get_task(task_id))
            ctx.add(5, f"reject.comment.{source}", "PASS" if good else "FAIL",
                    "Отклонение без комментария запрещено", response.status_code)
        ctx.case(5, f"reject.comment.{source}", "4xx и неизменность", reject, mutates=True)

    for source in STATES:
        def transfer(source=source):
            task_id = prepare(ctx, source)
            before = ctx.get_task(task_id)
            response = ctx.call("task", "POST", ctx.path("transfer", task_id=task_id),
                                json={**ctx.config["status_body"], "to_department": ctx.config["third_department"]})
            after = ctx.get_task(task_id)
            good = (response.status_code == 200 and after["status"] == "new" and after["assignee"] is None
                    and after["to_department"] == ctx.config["third_department"]) if source not in ("done", "rejected") else (
                        400 <= response.status_code < 500 and snapshot(before) == snapshot(after))
            ctx.add(5, f"transfer.{source}", "PASS" if good else "FAIL",
                    "Передача сбрасывает статус/исполнителя, терминальные задачи неизменяемы",
                    response.status_code, {"before": before, "after": after})
        ctx.case(5, f"transfer.{source}", "Правила передачи", transfer, mutates=True)

    for field in ("department", "status", "priority", "assignee"):
        def filters(field=field):
            task = ctx.create()
            value = task["to_department"] if field == "department" else task[field]
            response = ctx.call("task", "GET", ctx.path("tasks"), params={field: value})
            items = response.json()
            def matches(item):
                if field == "department":
                    return value in (item["from_department"], item["to_department"])
                return item[field] == value
            good = response.status_code == 200 and any(item["id"] == task["id"] for item in items)
            good &= all(matches(item) for item in items)
            ctx.add(5, f"filters.{field}", "PASS" if good else "FAIL",
                    "Список содержит созданную задачу и только подходящие записи",
                    {"status": response.status_code, "items": len(items)})
        ctx.case(5, f"filters.{field}", "Фильтрация задач", filters, mutates=True)
