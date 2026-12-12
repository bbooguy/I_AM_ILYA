from bankscope.generators.payloads import fuzz_cases


def run(ctx):
    for label, payload, valid in fuzz_cases(ctx.config["task_template"], ctx.config.get("title_max", 200)):
        def check(label=label, payload=payload, valid=valid):
            response = ctx.call("task", "POST", ctx.path("tasks"), json=payload)
            code = response.status_code
            if code >= 500:
                status = "FAIL"
            elif valid is None:
                status = "PASS" if code < 500 else "FAIL"
            else:
                status = "PASS" if (200 <= code < 300 if valid else 400 <= code < 500) else "FAIL"
            expected = "Без 5xx, правило требует уточнения" if valid is None else ("2xx" if valid else "4xx")
            ctx.add(4, f"fuzz.{label}", status, expected, code, {"request": payload, "response": response.text[:400]},
                    "Валидировать тело запроса до изменения состояния.")
        ctx.case(4, f"fuzz.{label}", "Ввод не вызывает 5xx", check, mutates=True)

    for label, kwargs in (("invalid_json", {"content": b"{", "headers": {"Content-Type": "application/json"}}),
                          ("empty_body", {"content": b""}),
                          ("wrong_content_type", {"content": b"not-json", "headers": {"Content-Type": "text/plain"}}),
                          ("nested", {"json": {"title": {"nested": [{"x": []}]}}})):
        def malformed(label=label, kwargs=kwargs):
            response = ctx.call("task", "POST", ctx.path("tasks"), **kwargs)
            ctx.add(4, f"fuzz.{label}", "PASS" if 400 <= response.status_code < 500 else "FAIL",
                    "4xx", response.status_code)
        ctx.case(4, f"fuzz.{label}", "4xx", malformed, mutates=True)
