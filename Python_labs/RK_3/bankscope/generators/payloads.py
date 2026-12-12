from datetime import datetime, timedelta, timezone
from uuid import uuid4


STATES = ("new", "in_progress", "on_review", "done", "rejected")
TRANSITIONS = {
    "new": {"in_progress"},
    "in_progress": {"on_review", "rejected"},
    "on_review": {"done", "rejected"},
    "done": set(),
    "rejected": set(),
}
PATHS_TO_STATE = {
    "new": (),
    "in_progress": ("in_progress",),
    "on_review": ("in_progress", "on_review"),
    "done": ("in_progress", "on_review", "done"),
    "rejected": ("in_progress", "rejected"),
}


def task_payload(template: dict) -> dict:
    return {**template, "title": f"rk3-{uuid4().hex[:12]}",
            "deadline": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()}


def fuzz_cases(template: dict, title_max: int = 200):
    valid = task_payload(template)
    yield "valid", valid, True
    for field, values in {
        "title": ["", None, 17, "x" * (title_max + 1)],
        "priority": ["urgent", "", 4],
        "deadline": ["2026-13-45", 2],
        "to_department": ["", None, "\u0000", "' OR 1=1 --", "不存在"],
    }.items():
        for index, value in enumerate(values):
            # Arbitrary department names have no documented expected status.
            expected = None if field == "to_department" and index >= 2 else False
            yield f"{field}.{index}", {**valid, field: value}, expected
    for priority in ("low", "high", "critical"):
        yield f"priority.valid.{priority}", {**valid, "priority": priority}, True
    yield "title.very_long", {**valid, "title": "x" * 20000}, False
    yield "department.same", {**valid, "to_department": valid["from_department"]}, None
    optional = {key: value for key, value in valid.items() if key not in ("description", "assignee")}
    yield "optional.absent", optional, True
    for label, deadline in (
        ("past", "2020-01-01T00:00:00Z"),
        ("leap", "2028-02-29T12:00:00Z"),
        ("now", datetime.now(timezone.utc).isoformat()),
    ):
        yield f"deadline.{label}", {**valid, "deadline": deadline}, None
    for priority in ("HIGH", " high "):
        yield f"priority.boundary.{priority!r}", {**valid, "priority": priority}, None
    for length in (1, title_max):
        yield f"title.boundary.{length}", {**valid, "title": "x" * length}, True
    yield "missing.title", {key: value for key, value in valid.items() if key != "title"}, False
    yield "extra", {**valid, "unknown": "value"}, None
