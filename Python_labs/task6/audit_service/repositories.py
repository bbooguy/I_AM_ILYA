import json
import os
import threading
from pathlib import Path

from audit_service.schemas import AuditRecord
from common.legacy import legacy_rows
from common.repositories import atomic_text_file, next_id
from common.schemas import TaskEvent


class AuditRepository:
    def __init__(self, path: str):
        self._path = Path(path)
        self._lock = threading.Lock()
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def initialize(self) -> None:
        with self._lock:
            if self._path.exists():
                self._read()
                return
            with atomic_text_file(self._path) as stream:
                for row in legacy_rows(self._path, "audit_log"):
                    if row["old_value"] is not None:
                        row["old_value"] = json.loads(row["old_value"])
                    row["new_value"] = json.loads(row["new_value"])
                    record = AuditRecord.model_validate(row)
                    stream.write(record.model_dump_json() + "\n")

    def _read(self) -> list[dict]:
        with self._path.open(encoding="utf-8") as stream:
            return [json.loads(line) for line in stream]

    def add(self, event: TaskEvent) -> AuditRecord:
        with self._lock:
            rows = self._read()
            existing = next((row for row in rows if row["event_id"] == event.event_id), None)
            if existing is not None:
                return AuditRecord.model_validate(existing)
            record = AuditRecord(id=next_id(rows), **event.model_dump())
            with self._path.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(record.model_dump_json() + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            return record

    def get_all(self, task_id: int | None, actor: str | None) -> list[AuditRecord]:
        with self._lock:
            rows = self._read()
        return [
            AuditRecord.model_validate(row) for row in reversed(rows)
            if (task_id is None or row["task_id"] == task_id)
            and (actor is None or row["actor"] == actor)
        ]
