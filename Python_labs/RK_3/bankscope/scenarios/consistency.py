from datetime import datetime


def valid_audit_entry(item, action, task_id):
    if item.get("task_id") != task_id or item.get("action") != action:
        return False
    if not isinstance(item.get("actor"), str) or not item["actor"].strip():
        return False
    try:
        stamp = datetime.fromisoformat(item["timestamp"].replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return False
    except (ValueError, TypeError, KeyError, AttributeError):
        return False
    if not isinstance(item.get("new_value"), dict):
        return False
    if action == "task_created":
        return "old_value" in item and item["old_value"] is None
    if action == "status_changed":
        return isinstance(item.get("old_value"), dict) and item["old_value"].get("status") != item["new_value"].get("status")
    return True


from datetime import datetime, timedelta, timezone


def run(ctx):
    for action in ("task_created", "status_changed", "deadline_near"):
        def events(action=action):
            task = ctx.create()
            if action == "status_changed":
                ctx.change(task["id"], "in_progress")
            elif action == "deadline_near":
                deadline = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
                ctx.call("task", "PATCH", ctx.path("task", task_id=task["id"]),
                         json={**ctx.config["status_body"], "deadline": deadline})
            audit_required = action != "deadline_near"
            notifications, audit = ctx.wait_events(task["id"], action, audit_required=audit_required)
            complete = all(valid_audit_entry(item, action, task["id"]) for item in audit)
            good = len(notifications) == 1 and (len(audit) == 1 and complete if audit_required else True)
            ctx.add(8, f"events.{action}", "PASS" if good else "FAIL",
                    "Одно уведомление и полная запись аудита; deadline_near — уведомление",
                    {"notifications": len(notifications), "audit": len(audit)},
                    {"notifications": notifications, "audit": audit},
                    "Обеспечить доставку и идемпотентность по event_id.")
        ctx.case(8, f"events.{action}", "События доставлены в срок", events, mutates=True)

    def mark_read():
        task = ctx.create()
        notifications, _ = ctx.wait_events(task["id"], "task_created")
        if not notifications:
            raise ValueError("Нет уведомления для отметки")
        notification_id = notifications[0]["id"]
        response = ctx.call("notification", "POST", ctx.path("read_notification", id=notification_id))
        later = ctx.call("notification", "GET", ctx.path("notifications")).json()
        good = response.status_code == 200 and any(n["id"] == notification_id and n["is_read"] for n in later)
        ctx.add(8, "notifications.read", "PASS" if good else "FAIL", "Прочитанность сохраняется", response.status_code)
    ctx.case(8, "notifications.read", "Прочитанность сохраняется", mark_read, mutates=True)

    def audit_filter():
        task = ctx.create()
        _, entries = ctx.wait_events(task["id"], "task_created")
        if not entries:
            raise ValueError("No audit fixture")
        actor = entries[0]["actor"]
        response = ctx.call("audit", "GET", ctx.path("audit"), params={"actor": actor})
        items = response.json()
        good = response.status_code == 200 and any(item["task_id"] == task["id"] for item in items)
        good &= all(item["actor"] == actor for item in items)
        ctx.add(8, "audit.filter_actor", "PASS" if good else "FAIL",
                "Фильтр actor возвращает записи выбранного автора",
                {"status": response.status_code, "items": len(items)})
    ctx.case(8, "audit.filter_actor", "Фильтрация журнала по actor", audit_filter, mutates=True)
