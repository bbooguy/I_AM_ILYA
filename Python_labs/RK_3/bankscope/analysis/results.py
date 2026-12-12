from dataclasses import asdict, dataclass, field
from math import ceil
from statistics import median


@dataclass
class Result:
    module: int
    check: str
    status: str
    expected: str
    actual: object
    evidence: dict = field(default_factory=dict)
    recommendation: str = ""

    def to_dict(self):
        return asdict(self)


def http_status(code: int, expected: tuple[int, ...]) -> str:
    return "PASS" if code in expected else "FAIL"


def timings(values: list[float]) -> dict:
    if not values:
        raise ValueError("Нет замеров")
    ordered = sorted(values)
    return {
        "samples": len(values),
        "median_ms": round(median(values), 3),
        "p95_ms": round(ordered[ceil(0.95 * len(values)) - 1], 3),
    }


def snapshot(task: dict) -> dict:
    fields = ("status", "assignee", "to_department", "description", "updated_at", "version")
    return {key: task[key] for key in fields if key in task}


def mutation_metrics(baseline: list[Result], mutants: dict[str, list[Result]], targets: dict) -> dict:
    original = {item.check: item.status for item in baseline}
    detected = {}
    for name, checks in targets.items():
        statuses = {item.check: item.status for item in mutants.get(name, [])}
        detected[name] = any(original.get(key) == "PASS" and statuses.get(key) == "FAIL" for key in checks)
    total = len(detected)
    return {"detected": detected, "recall": sum(detected.values()) / total if total else None,
            "false_positive_rate": None,
            "false_positive_note": "Нужна независимая разметка оригинального стенда; FAIL оригинала не равен ложному срабатыванию."}
