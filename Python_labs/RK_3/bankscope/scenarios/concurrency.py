from concurrent.futures import ThreadPoolExecutor
from threading import Barrier


def run(ctx):
    repetitions = ctx.config.get("race_repetitions", 20)
    workers = ctx.config.get("concurrency", 5)
    def scenario():
        runs = []
        for _ in range(repetitions):
            task = ctx.create()
            barrier = Barrier(workers)
            def claim(_):
                barrier.wait(timeout=ctx.config.get("timeout", 3) * 3)
                return ctx.change(task["id"], "in_progress").status_code
            with ThreadPoolExecutor(max_workers=workers) as pool:
                codes = list(pool.map(claim, range(workers)))
            _, audit = ctx.wait_events(task["id"], "status_changed")
            successes = sum(200 <= code < 300 for code in codes)
            final = ctx.get_task(task["id"])
            good = successes == 1 and all(code == 200 or 400 <= code < 500 for code in codes)
            good &= final["status"] == "in_progress" and len(audit) == 1
            runs.append({"codes": codes, "status": final["status"], "audit_count": len(audit), "ok": good})
        failures = sum(not item["ok"] for item in runs)
        ctx.add(7, "concurrency.claim", "FAIL" if failures else "PASS",
                "Один успех, 4xx остальных, in_progress, одна запись аудита",
                {"repetitions": repetitions, "violation_rate": failures / repetitions}, {"runs": runs})
    ctx.case(7, "concurrency.claim", "Не менее 20 гонок по 5–10 запросов", scenario, mutates=True)
