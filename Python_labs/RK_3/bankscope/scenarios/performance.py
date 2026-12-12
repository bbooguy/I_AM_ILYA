from bankscope.analysis.results import timings


def run(ctx):
    for service, path in ctx.config["performance_endpoints"]:
        def measure(service=service, path=path):
            values, failures = [], 0
            for _ in range(ctx.config.get("performance_samples", 50)):
                response, elapsed = ctx.client.request(service, "GET", path, token=ctx.role_token(service, path))
                values.append(elapsed)
                failures += response.status_code != 200
            ctx.add(9, f"performance.{service}.{path}", "FAIL" if failures else "PASS",
                    "Не менее 50 ответов 200; медиана и P95", {**timings(values), "non_200": failures})
        ctx.case(9, f"performance.{service}.{path}", "Распределение задержек", measure)
