from collections import Counter
from html import escape
import json
from pathlib import Path
import re


SENSITIVE = re.compile(r"password|passwd|secret|authorization|access_token|refresh_token|^token$", re.I)


def redact(value, secrets=()):
    if isinstance(value, dict):
        return {key: "[REDACTED]" if SENSITIVE.search(key) else redact(item, secrets)
                for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [redact(item, secrets) for item in value]
    if isinstance(value, str):
        for secret in sorted((s for s in secrets if s), key=len, reverse=True):
            value = value.replace(secret, "[REDACTED]")
        value = re.sub(r"Bearer\s+[^\s\"<>]+", "Bearer [REDACTED]", value, flags=re.I)
        return re.sub(r"eyJ[\w-]+\.[\w-]+\.[\w-]+", "[REDACTED]", value)
    return value


def write_report(folder: Path, results, metadata: dict, secrets=()):
    folder.mkdir(parents=True, exist_ok=True)
    data = redact({"metadata": metadata, "counts": dict(Counter(r.status for r in results)),
                   "results": [r.to_dict() for r in results]}, secrets)
    (folder / "results.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = []
    for item in data["results"]:
        actual = escape(json.dumps(item["actual"], ensure_ascii=False, indent=2))
        evidence = escape(json.dumps(item["evidence"], ensure_ascii=False, indent=2))
        details = (f'<details><summary>Наблюдения HTTP</summary><pre>{evidence}</pre></details>'
                   if item["evidence"] else "")
        rows.append(
            f'<tr><td>{item["module"]}</td><td>{escape(item["check"])}</td>'
            f'<td class="{item["status"]}">{escape(item["status"])}</td>'
            f'<td>{escape(item["expected"])}</td><td><pre>{actual}</pre>'
            f'{details}</td>'
            f'<td>{escape(item["recommendation"])}</td></tr>'
        )
    counts = escape(json.dumps(data["counts"], ensure_ascii=False))
    document = """<!doctype html><html lang="ru"><meta charset="utf-8">
<title>РК-3 · HTTP-аудит</title><style>
body{font:15px/1.5 system-ui;margin:2rem;color:#203449;background:#f3f5f8}
table{width:100%;table-layout:fixed;border-collapse:collapse;background:white;font-size:14px}
td,th{border:1px solid #cbd6df;padding:.5rem;vertical-align:top;text-align:left;overflow-wrap:anywhere}
th:nth-child(1){width:6%}th:nth-child(2){width:22%}th:nth-child(3){width:14%}
th:nth-child(4){width:19%}th:nth-child(5){width:25%}th:nth-child(6){width:14%}
pre{white-space:pre-wrap;overflow-wrap:anywhere;max-width:40rem}
.PASS{color:#176442}.FAIL,.POLICY_FAIL{color:#a22626}.SKIP{color:#665619}.ERROR{color:#8546a0}
</style><h1>Проверка внешнего HTTP API</h1><p>""" + counts + """</p>
<table><thead><tr><th>Модуль</th><th>Проверка</th><th>Вердикт</th><th>Ожидание</th>
<th>Ответ и данные</th><th>Рекомендация</th></tr></thead><tbody>""" + "".join(rows) + "</tbody></table></html>"
    (folder / "index.html").write_text(document, encoding="utf-8")
    return data
