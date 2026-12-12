import argparse
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from bankscope.config import load_config
from bankscope.reports.writer import write_report
from bankscope.scenarios import access, auth, concurrency, consistency, discovery, fuzz, performance, policy, workflow
from bankscope.scenarios.context import Context
from bankscope.transport.client import Client


def parser():
    command = argparse.ArgumentParser(description="РК-3: аудит собственного учебного HTTP API")
    command.add_argument("--config", required=True)
    command.add_argument("--output", default="reports/latest")
    command.add_argument("--profile", choices=("read-only", "full"), default="read-only")
    command.add_argument("--timeout", type=float)
    command.add_argument("--concurrency", type=int)
    command.add_argument("--confirm-disposable-db", action="store_true")
    return command


def main(argv=None):
    args = parser().parse_args(argv)
    config = load_config(args.config)
    if args.timeout is not None:
        config["timeout"] = args.timeout
    if args.concurrency is not None:
        config["concurrency"] = args.concurrency
    workers = config.get("concurrency", 5)
    if not 5 <= workers <= 10 or config.get("race_repetitions", 20) < 20:
        raise ValueError("Параллелизм 5–10, повторений гонки не менее 20")
    if config.get("performance_samples", 50) < 50 or config.get("timeout", 3) <= 0:
        raise ValueError("Нужно не менее 50 замеров и положительный timeout")
    client = Client(config["services"], config.get("timeout", 3), workers)
    ctx = Context(config, client, args.confirm_disposable_db and args.profile == "full")
    try:
        for module in (discovery, auth, access, fuzz, workflow, concurrency, consistency, performance, policy):
            module.run(ctx)
        write_report(Path(args.output), ctx.results,
                     {"started_at": ctx.started, "completed_at": datetime.now(timezone.utc).isoformat(),
                      "profile": args.profile, "http_requests": client.requests,
                      "services": config["services"],
                      "config_sha256": hashlib.sha256(Path(args.config).read_bytes()).hexdigest(),
                      "expired_token_note": "Искусственный exp=1 не изолирует срок JWT. Реальная проверка использует expiry_fixture или предоставленный подписанный expired_token."},
                     ctx.secrets)
    finally:
        client.close()
    print(f"Отчёт записан в {args.output}")
    return 2 if any(r.status in ("FAIL", "ERROR") for r in ctx.results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
