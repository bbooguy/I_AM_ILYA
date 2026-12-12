"""Подготовка стенда и мутантов отделена от HTTP-аудитора."""

import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bankscope.analysis.results import Result, mutation_metrics
from bankscope.scenarios.context import Context
from bankscope.transport.client import Client, TransportError
from bankscope.reports.writer import write_report

MUTATIONS = {
    "role_bypass": {
        "file": "task_service/services.py",
        "old": 'if data.status == "done" and data.actor not in (',
        "new": 'if False and data.status == "done" and data.actor not in (',
        "target": ["access.assignee.done", "access.outsider.done"],
    },
    "closed_reopen": {
        "file": "task_service/services.py",
        "old": '"done": set(),',
        "new": '"done": {"in_progress"},',
        "target": ["state.done.in_progress"],
    },
}


def compose(folder, *arguments, check=True):
    files = ["-f", "docker-compose.yml"]
    if (folder / "compose.directory.json").exists():
        files += ["-f", "compose.directory.json"]
    return subprocess.run(
        ["docker", "compose", "--project-name", "rk3-disposable", *files, *arguments],
        cwd=folder, check=check, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )


def prepare(source, variant, batch, with_directory=False):
    folder = ROOT / "experiments" / "work" / batch / variant
    if folder.exists():
        raise ValueError(f"Каталог уже существует: {folder}. Выберите новый --run-name.")
    shutil.copytree(source, folder, ignore=shutil.ignore_patterns(
        ".git", ".venv", "__pycache__", "docs", "*.json", "*.jsonl", ".env",
    ))
    if variant in MUTATIONS:
        mutation = MUTATIONS[variant]
        path = folder / mutation["file"]
        original = path.read_text()
        if original.count(mutation["old"]) != 1:
            raise ValueError("Исходник не соответствует описанию мутации")
        path.write_text(original.replace(mutation["old"], mutation["new"]))
    env = {
        "TASK_PORT": "8001", "NOTIFICATION_PORT": "8002", "AUDIT_PORT": "8003",
        "TASK_HOST_PORT": "18101", "NOTIFICATION_HOST_PORT": "18102", "AUDIT_HOST_PORT": "18103",
        "BIND_ADDRESS": "127.0.0.1",
        "TASK_DATA_PATH": "/data/tasks.json", "NOTIFICATION_DATA_PATH": "/data/notifications.json",
        "AUDIT_DATA_PATH": "/data/audit.jsonl", "NOTIFICATION_URL": "http://notification:8002",
        "AUDIT_URL": "http://audit:8003", "EVENT_TIMEOUT_SECONDS": ".5",
        "DEADLINE_WINDOW_HOURS": "24", "DEADLINE_SCAN_SECONDS": ".2",
        "DEPARTMENT_MANAGERS_JSON": '{"Кредитный":"Менеджер РК3"}',
    }
    (folder / ".env").write_text("\n".join(f"{key}='{value}'" for key, value in env.items()) + "\n")
    if with_directory:
        install_directory(folder)
    return folder


def install_directory(folder):
    """Explicit extension, never presented as the unmodified task6."""
    shutil.copy2(ROOT / "stand_support/guard.py", folder / "common/jwt_guard.py")
    directory = folder / "directory_service"
    directory.mkdir()
    (directory / "__init__.py").write_text("")
    shutil.copy2(ROOT / "stand_support/directory.py", directory / "api.py")
    (directory / "Dockerfile").write_text(
        'FROM python:3.11-slim\nWORKDIR /app\nCOPY requirements.txt .\n'
        'RUN pip install --no-cache-dir -r requirements.txt\n'
        'COPY directory_service directory_service\n'
        'ENTRYPOINT ["uvicorn", "directory_service.api:app", "--host", "0.0.0.0", "--port", "8004"]\n')
    shared = {"DIRECTORY_URL": "http://directory:8004", "SERVICE_EVENT_KEY": "disposable-event-key"}
    services = {}
    for service in ("task", "notification", "audit"):
        path = folder / f"{service}_service/api.py"
        with path.open("a") as stream:
            stream.write(f'\nfrom common.jwt_guard import install\ninstall(app, "{service}")\n')
        services[service] = {"environment": shared,
                             "depends_on": {"directory": {"condition": "service_healthy"}}}
    path = folder / "task_service/services.py"
    code = path.read_text().replace("import hashlib", "import hashlib\nimport os")
    code = code.replace('httpx.Client(timeout=timeout, trust_env=False)',
                        'httpx.Client(timeout=timeout, trust_env=False, headers={"X-RK3-Service-Key": os.environ["SERVICE_EVENT_KEY"]})')
    path.write_text(code)
    services["directory"] = {
        "build": {"context": ".", "dockerfile": "directory_service/Dockerfile"},
        "environment": {"JWT_SIGNING_KEY": "rk3-disposable-signing-key", "ENFORCE_ACTIVE": "false"},
        "ports": ["127.0.0.1:18104:8004"], "networks": ["bank_net"],
        "healthcheck": {"test": ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8004/health').close()"],
                        "interval": "2s", "timeout": "2s", "retries": 10}}
    (folder / "compose.directory.json").write_text(json.dumps({"services": services}, indent=2))


def wait_ready(config):
    deadline = time.monotonic() + 90
    with httpx.Client(timeout=2, trust_env=False) as client:
        while time.monotonic() < deadline:
            try:
                if all(client.get(url + "/health").status_code == 200 for url in config["services"].values()):
                    return
            except httpx.RequestError:
                pass
            time.sleep(.5)
    raise RuntimeError("Сервисы не стали готовы за 90 секунд")


def outage(config, folder, output):
    client = Client(config["services"], config["timeout"], config["concurrency"])
    ctx = Context(config, client, confirmed=True)
    try:
        if config.get("authentication_required"):
            directory = config.get("directory_service", "directory")
            login = ctx.call(directory, "POST", ctx.path("login"), json=config["accounts"]["author"])
            if login.status_code != 200:
                raise ValueError("Outage authentication precondition failed")
            token = login.json()["access_token"]
            ctx.tokens["author"] = token
            ctx.secrets.append(token)
        for service in ("notification", "audit"):
            task_id = None
            try:
                compose(folder, "stop", service)
                started = time.monotonic()
                response = ctx.call("task", "POST", ctx.path("tasks"),
                                    json={**config["task_template"], "title": f"outage-{service}"})
                elapsed = time.monotonic() - started
                if response.status_code in (200, 201):
                    task_id = response.json()["id"]
                health = ctx.call("task", "GET", ctx.path("health"))
                ctx.add(8, f"outage.{service}", "PASS" if response.status_code in (200, 201) and health.status_code == 200 else "FAIL",
                        "Task отвечает без 5xx при остановленном зависимом сервисе",
                        {"create": response.status_code, "health": health.status_code, "seconds": elapsed})
            except TransportError as error:
                ctx.add(8, f"outage.{service}", "FAIL",
                        "Task не зависает при остановке зависимости", type(error).__name__)
            finally:
                compose(folder, "start", service)
                wait_ready(config)
            if task_id is not None:
                # A bounded observation, not an expectation of mandatory redelivery.
                time.sleep(.5)
                endpoint = config["paths"]["notifications" if service == "notification" else "audit"]
                response = ctx.call(service, "GET", endpoint)
                count = sum(item.get("task_id") == task_id for item in response.json())
                ctx.add(8, f"redelivery.{service}", "OBSERVATION", "Повторная доставка не обязательна",
                        {"entries_after_restart": count})
        write_report(output, ctx.results, {"experiment": "dependency outage"}, ctx.secrets)
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=ROOT.parent / "task6")
    parser.add_argument("--run-name", default="run-01")
    parser.add_argument("--with-directory", action="store_true", help="Явно дополненная копия task6 с Directory/JWT")
    parser.add_argument("--confirm-disposable-db", action="store_true", required=True)
    args = parser.parse_args()
    config_name = "config/jwt-stand.json" if args.with_directory else "config/stand.json"
    config = json.loads((ROOT / config_name).read_text())
    folder = None
    results = {}
    manifest = {}
    root_output = ROOT / "reports" / args.run_name
    root_output.mkdir(parents=True, exist_ok=False)
    try:
        for variant in ("original", *MUTATIONS):
            # Source reading is confined to preparing a Docker stand or mutation.
            base = ROOT / "experiments/work" / args.run_name / variant
            if base.exists():
                raise ValueError(f"Remove or move only the old disposable copy {base}")
            folder = prepare(args.source, variant, args.run_name, args.with_directory)
            startup_started = time.monotonic()
            result = compose(folder, "up", "-d", "--build")
            (root_output / f"{variant}-compose.log").write_text(result.stdout)
            wait_ready(config)
            startup_seconds = time.monotonic() - startup_started
            if variant == "original" and not args.with_directory:
                with httpx.Client(timeout=3, trust_env=False) as observer:
                    before = observer.get(config["services"]["task"] + config["paths"]["tasks"]).json()
                    readonly = subprocess.run([sys.executable, "-m", "bankscope", "--config", config_name,
                                               "--output", str(root_output / "read-only")], cwd=ROOT, capture_output=True, text=True)
                    if readonly.returncode not in (0, 2):
                        raise RuntimeError(readonly.stderr)
                    after = observer.get(config["services"]["task"] + config["paths"]["tasks"]).json()
                    if before != after:
                        raise RuntimeError("Read-only profile changed stand data")
                    (root_output / "read-only/no-writes.json").write_text(json.dumps({"before": len(before), "after": len(after), "unchanged": True}))
            output = root_output / variant
            command = [sys.executable, "-m", "bankscope", "--config", config_name,
                       "--profile", "full", "--confirm-disposable-db", "--output", str(output)]
            run = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            if run.returncode not in (0, 2):
                raise RuntimeError(run.stderr)
            raw = json.loads((output / "results.json").read_text())
            results[variant] = [Result(**item) for item in raw["results"]]
            manifest[variant] = {"counts": raw["counts"], "exit_code": run.returncode, "startup_seconds_including_build": startup_seconds}
            if variant == "original":
                outage(config, folder, root_output / "outage")
            compose(folder, "down", "-v")
            folder = None
        metrics = mutation_metrics(results["original"], {key: value for key, value in results.items() if key != "original"},
                                   {key: value["target"] for key, value in MUTATIONS.items()})
        manifest["mutation_metrics"] = metrics
        manifest["stand_kind"] = "task6 plus explicit Directory/JWT extension" if args.with_directory else "original task6"
        manifest["mutations"] = MUTATIONS
        manifest["stand_source"] = str(args.source)
        manifest["source_hashes"] = {name: hashlib.sha256((args.source / name).read_bytes()).hexdigest()
                                     for name in ("docker-compose.yml", "task_service/services.py")}
        (root_output / "experiments.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    finally:
        if folder is not None:
            compose(folder, "down", "-v", check=False)


if __name__ == "__main__":
    main()
