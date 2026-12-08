import json
import os
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import IO, Generic, TypeVar

Document = TypeVar("Document")


@contextmanager
def atomic_text_file(path: Path) -> Iterator[IO[str]]:
    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False
        ) as stream:
            temporary_path = Path(stream.name)
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


class JsonRepository(Generic[Document]):
    def __init__(self, path: str):
        self._path = Path(path)
        self._lock = threading.Lock()
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _initialize(self, build_document: Callable[[], Document]) -> None:
        with self._lock:
            if not self._path.exists():
                self._write(build_document())
            else:
                self._read()

    def _read(self) -> Document:
        with self._path.open(encoding="utf-8") as stream:
            return json.load(stream)

    def _write(self, document: Document) -> None:
        with atomic_text_file(self._path) as stream:
            json.dump(document, stream, ensure_ascii=False, indent=2)
            stream.write("\n")


def next_id(items: list[dict]) -> int:
    return items[-1]["id"] + 1 if items else 1
