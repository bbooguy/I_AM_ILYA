import json
from pathlib import Path
from urllib.parse import urlsplit


def load_config(path: str) -> dict:
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    for name in ("task", "notification", "audit"):
        if name not in config["services"]:
            raise ValueError(f"Не задан сервис {name}")
    for url in config["services"].values():
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
            raise ValueError("Требуется HTTP URL без встроенных учётных данных")
    return config
