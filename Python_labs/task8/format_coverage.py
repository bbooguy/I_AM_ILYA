"""Собирает навигацию по измерениям coverage.py и оформляет страницы для сдачи."""

from html import escape, unescape
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from coverage import Coverage


REPORT = Path(__file__).resolve().with_name("coverage_task8")
FAVICON = re.compile(r'<link rel="icon"[^>]+href="favicon_32[^"]*\.png"[^>]*>')
KEYBOARD = re.compile(r'<img id="keyboard_icon"[^>]+>')
FILE_LINK = re.compile(r'<td class="name"><a href="([^"]+)">(.*?)</a></td>')
CUSTOM_STYLE = re.compile(r'href="(coverage_task8[^"]*\.css)"')
GROUPS = (
    ("Общие модули", ("bank/__init__.py", "bank/exceptions.py")),
    ("Данные и правила счетов", ("bank/models/",)),
    ("Хранилище в памяти", ("bank/repositories/",)),
    ("Банковские операции", ("bank/services/",)),
    ("Курсы валют", ("bank/external/",)),
)


def read_measurements() -> dict:
    coverage = Coverage()
    coverage.load()
    with TemporaryDirectory() as directory:
        export = Path(directory) / "measurements.json"
        coverage.json_report(outfile=str(export))
        return json.loads(export.read_text(encoding="utf-8"))


def module_cards(measurements: dict, links: dict[str, str]) -> str:
    cards = []
    for label, prefixes in GROUPS:
        files = []
        for name, result in sorted(measurements["files"].items()):
            if not name.startswith(prefixes):
                continue
            summary = result["summary"]
            count = summary["num_statements"]
            detail = (
                f'{summary["covered_lines"]} из {count} строк'
                if count else "Нет исполняемых строк"
            )
            if summary["num_branches"]:
                detail += f' · {summary["covered_branches"]} из {summary["num_branches"]} ветвей'
            files.append(
                f'<li><a href="{escape(links[name])}"><code>{escape(name)}</code></a>'
                f'<span>{escape(detail)}</span></li>'
            )
        if files:
            cards.append(f"<section><h2>{label}</h2><ul>{''.join(files)}</ul></section>")
    return "".join(cards)


def build_overview(original: str) -> str:
    measurements = read_measurements()
    totals = measurements["totals"]
    links = {
        unescape(re.sub(r"<[^>]+>", "", label)): href
        for href, label in FILE_LINK.findall(original)
    }
    stylesheet = CUSTOM_STYLE.search(original)
    if stylesheet is None or measurements["files"].keys() != links.keys():
        raise SystemExit("HTML-страницы и данные покрытия не совпадают. Сформируйте отчёт заново.")

    cards = module_cards(measurements, links)
    style = escape(stylesheet[1])
    return f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>ДЗ № 8 · Карта покрытия bank</title>
  <link rel="icon" href="data:,">
  <link rel="stylesheet" href="{style}">
</head>
<body class="task8-overview">
  <main>
    <h1>Покрытие банковской системы</h1>
    <p>Откройте модуль, чтобы увидеть исполненные строки и ветви в исходном коде.</p>
    <dl class="coverage-stats">
      <div><dt>Строки</dt><dd>{totals["covered_lines"]} / {totals["num_statements"]}</dd></div>
      <div><dt>Ветви</dt><dd>{totals["covered_branches"]} / {totals["num_branches"]}</dd></div>
      <div><dt>Итого</dt><dd>{totals["percent_covered_display"]}%</dd></div>
    </dl>
    <div class="coverage-modules">{cards}</div>
    <footer><a href="files.html">Таблица coverage.py</a> ·
      <a href="function_index.html">По функциям</a> ·
      <a href="class_index.html">По классам</a></footer>
  </main>
</body>
</html>
"""


def main() -> None:
    index = REPORT / "index.html"
    if not index.is_file():
        raise SystemExit("Сначала сформируйте coverage_task8 при помощи pytest-cov.")

    overview = index.read_text(encoding="utf-8")
    generator_index = REPORT / "files.html"
    if 'class="task8-overview"' in overview:
        original = generator_index.read_text(encoding="utf-8")
    else:
        original = overview

    revised_overview = build_overview(original)
    generator_index.write_text(original, encoding="utf-8")
    for page in REPORT.glob("*.html"):
        if page == index:
            continue
        source = page.read_text(encoding="utf-8")
        revised = FAVICON.sub('<link rel="icon" href="data:,">', source)
        revised = KEYBOARD.sub('<span id="keyboard_icon">Клавиши</span>', revised)
        revised = revised.replace('href="index.html">Files', 'href="files.html">Files')
        if revised != source:
            page.write_text(revised, encoding="utf-8")

    index.write_text(revised_overview, encoding="utf-8")
    for pattern in ("favicon_32*.png", "keybd_closed*.png"):
        for asset in REPORT.glob(pattern):
            asset.unlink()


if __name__ == "__main__":
    main()
