import json
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from bankscope import cli
from bankscope.analysis.results import Result, http_status, mutation_metrics, snapshot, timings
from bankscope.config import load_config
from bankscope.generators.payloads import fuzz_cases
from bankscope.reports.writer import redact, write_report
from bankscope.scenarios import access, auth, concurrency, consistency, discovery, fuzz, performance, policy, workflow
from bankscope.scenarios.context import Context
from bankscope.transport.client import Client, TransportError


@pytest.mark.parametrize(("code", "expected"), [(200, "PASS"), (401, "FAIL"), (500, "FAIL")])
def test_http_classification(code, expected):
    assert http_status(code, (200,)) == expected


def test_percentiles_and_snapshot():
    assert timings(list(range(1, 101))) == {"samples": 100, "median_ms": 50.5, "p95_ms": 95}
    assert timings([7])["p95_ms"] == 7
    with pytest.raises(ValueError):
        timings([])
    assert snapshot({"status": "new", "updated_at": "1", "title": "irrelevant"}) == {"status": "new", "updated_at": "1"}


def test_generator_preserves_template(config):
    original = dict(config["task_template"])
    cases = list(fuzz_cases(original))
    assert len(cases) >= 15 and any(valid is True for _, _, valid in cases)
    assert any(body.get("title") == "" for _, body, _ in cases)
    assert original == config["task_template"]


def test_report_masks_secrets_and_escapes_html(tmp_path):
    result = Result(2, "<script>", "FAIL", "401", {"password": "top-secret", "reply": "top-secret"},
                    {"token": "token-value"})
    data = write_report(tmp_path, [result], {"authorization": "Bearer token-value"}, ("top-secret",))
    text = (tmp_path / "index.html").read_text()
    assert "top-secret" not in text and "token-value" not in text
    assert "<script>" not in text and "&lt;script&gt;" in text
    assert data["counts"] == {"FAIL": 1}
    assert redact("Bearer anything") == "Bearer [REDACTED]"
    assert redact(["secret"], ("secret",)) == ["[REDACTED]"]


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.ConnectError])
def test_network_errors_are_error_not_fail(config, error):
    calls = []
    def fail(request):
        calls.append(request)
        raise error("do-not-log-this-secret")
    client = Client(config["services"], transport=httpx.MockTransport(fail))
    ctx = Context(config, client, True)
    ctx.case(1, "network", "200", lambda: client.request("task", "GET", "/health"))
    assert ctx.results[-1].status == "ERROR"
    assert ctx.results[-1].actual == error.__name__
    assert len(calls) == 2
    with pytest.raises(TransportError):
        client.request("task", "POST", "/tasks")
    assert len(calls) == 3
    client.close()


def test_no_writes_without_confirmation(ctx):
    ctx.confirmed = False
    ctx.case(4, "write", "2xx", lambda: pytest.fail("must not run"), mutates=True)
    assert ctx.results[-1].status == "SKIP"
    with pytest.raises(ValueError):
        ctx.call("task", "POST", "/tasks")


def test_scenario_modules_execute_over_mock_http(ctx):
    for module in (discovery, auth, access, fuzz, workflow, concurrency, consistency, performance, policy):
        module.run(ctx)
    assert not [r for r in ctx.results if r.status == "ERROR"]
    assert {r.module for r in ctx.results} >= set(range(1, 11))
    assert next(r for r in ctx.results if r.check == "state.done.in_progress").status == "PASS"
    assert next(r for r in ctx.results if r.check == "concurrency.claim").actual["violation_rate"] == 0
    assert next(r for r in ctx.results if r.check == "access.idor").status == "FAIL"
    assert next(r for r in ctx.results if r.check == "events.task_created").status == "PASS"


def test_login_flow(ctx):
    ctx.config["services"]["directory"] = ctx.config["services"]["task"]
    ctx.config["accounts"] = {"author": {"login": "author", "password": "correct"}}
    auth.run(ctx)
    assert ctx.tokens["author"] == "a-valid-test-token"
    assert "a-valid-test-token" in ctx.secrets
    assert next(r for r in ctx.results if r.check == "login.wrong").status == "PASS"


def test_policy_is_separate(ctx):
    ctx.config["deactivation"] = {"service": "task", "method": "POST", "path": "/notifications/1/read", "body": {}}
    ctx.tokens["employee"] = "old-token"
    ctx.create()
    policy.run(ctx)
    assert ctx.results[-1].status == "POLICY_FAIL"


def test_errors_and_contract_failures(ctx):
    ctx.case(1, "json", "JSON", lambda: json.loads("broken"))
    assert ctx.results[-1].status == "ERROR"
    with patch.object(ctx, "call", return_value=httpx.Response(404, json={})):
        discovery.run(ctx)
    assert any(r.status == "FAIL" for r in ctx.results)


def test_metrics_compare_only_target_regressions():
    baseline = [Result(3, "role", "PASS", "", "")]
    mutant = [Result(3, "role", "FAIL", "", "")]
    metrics = mutation_metrics(baseline, {"bad": mutant}, {"bad": ["role"]})
    assert metrics["recall"] == 1
    assert metrics["false_positive_rate"] is None
    assert mutation_metrics([], {}, {})["recall"] is None


def test_configuration_rejects_embedded_credentials(tmp_path, config):
    config["services"]["task"] = "https://user:password@example.org"
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    with pytest.raises(ValueError):
        load_config(str(path))


def test_config_missing_required_service(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"services": {}}')
    with pytest.raises(ValueError):
        load_config(str(path))


def test_cli_readonly_generates_reports(tmp_path, config, stand):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    factory = Client
    with patch.object(cli, "Client", side_effect=lambda services, timeout, concurrency:
                      factory(services, timeout, concurrency, transport=httpx.MockTransport(stand.handle))):
        assert cli.main(["--config", str(path), "--output", str(tmp_path / "report")]) == 2
    data = json.loads((tmp_path / "report/results.json").read_text())
    assert data["counts"]["SKIP"] > 0
    assert data["counts"]["FAIL"] >= 1
    assert not stand.tasks


@pytest.mark.parametrize(("key", "value"), [("concurrency", 11), ("race_repetitions", 19),
                                          ("performance_samples", 49), ("timeout", 0)])
def test_cli_rejects_unsafe_limits(tmp_path, config, key, value):
    config[key] = value
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config))
    with pytest.raises(ValueError):
        cli.main(["--config", str(path)])


@pytest.mark.parametrize("mutant", ["role", "state"])
def test_auditor_catches_injected_http_defects(config, stand, mutant):
    def altered(request):
        if request.method == "PATCH" and request.url.path.endswith("/status"):
            payload = json.loads(request.content)
            task_id = int(request.url.path.split("/")[2])
            task = stand.tasks[task_id]
            if mutant == "role" and payload["status"] == "done":
                payload["actor"] = task["author"]
                request = httpx.Request(request.method, request.url, json=payload)
            if mutant == "state" and task["status"] == "done" and payload["status"] == "in_progress":
                task["status"] = "new"
        return stand.handle(request)
    client = Client(config["services"], transport=httpx.MockTransport(altered))
    context = Context(config, client, confirmed=True)
    try:
        if mutant == "role":
            access.run(context)
            check = "access.assignee.done"
        else:
            workflow.run(context)
            check = "state.done.in_progress"
        assert next(item for item in context.results if item.check == check).status == "FAIL"
    finally:
        client.close()


def test_expired_signed_fixture_is_sent_as_configured(ctx):
    ctx.config["expired_token"] = "expired-test-token"
    auth.run(ctx)
    assert next(item for item in ctx.results if item.check == "auth.expired_signed").status == "FAIL"
    assert "expired-test-token" in ctx.secrets


def test_server_error_during_fuzzing_is_fail(ctx):
    with patch.object(ctx, "call", return_value=httpx.Response(500, text="server error")):
        fuzz.run(ctx)
    assert all(item.status == "FAIL" for item in ctx.results)


def test_invalid_json_and_event_timeout(ctx):
    with patch.object(ctx, "call", return_value=httpx.Response(200, text="invalid-json")):
        ctx.case(1, "json.decode", "JSON", lambda: ctx.call("task", "GET", "/tasks").json())
    assert ctx.results[-1].status == "ERROR"
    assert ctx.wait_events(999, "task_created") == ([], [])


def test_missing_expected_route_is_fail(ctx):
    with patch.object(ctx, "call", return_value=httpx.Response(200, json={"paths": {}})):
        discovery.run(ctx)
    assert any(item.check == "openapi.task" and item.status == "FAIL" for item in ctx.results)


# These regressions reproduce the gaps identified during the second requirements review.
def test_wrong_password_uses_existing_user(config):
    seen = []
    def insecure(request):
        if request.url.path == "/auth/login":
            body = json.loads(request.content)
            seen.append(body)
            # Defect: any password works for an existing user.
            return httpx.Response(200, json={"access_token": "test-issued"}) if body["login"] == "real" else httpx.Response(401)
        return httpx.Response(401)
    config["services"]["directory"] = "http://directory.test"
    config["accounts"] = {"author": {"login": "real", "password": "correct"}}
    client = Client(config["services"], transport=httpx.MockTransport(insecure))
    context = Context(config, client, True)
    auth.run(context)
    assert next(r for r in context.results if r.check == "login.wrong").status == "FAIL"
    assert seen[-1]["login"] == "real" and seen[-1]["password"] != "correct"
    client.close()


def test_revocation_rejects_initially_invalid_token(ctx):
    ctx.config["deactivation"] = {"service": "directory", "method": "PATCH", "path": "/employees/1", "body": {"is_active": False}}
    ctx.tokens["employee"] = "already-invalid"
    with patch.object(ctx, "call", return_value=httpx.Response(401)) as call:
        policy.run(ctx)
    assert ctx.results[-1].status == "ERROR"
    assert call.call_count == 1


def test_missing_role_never_becomes_anonymous(ctx):
    ctx.config["authentication_required"] = True
    access.run(ctx)
    assert all(r.status == "SKIP" for r in ctx.results)
    assert not ctx.client.requests


@pytest.mark.parametrize("field,value", [("actor", None), ("timestamp", None), ("timestamp", "not-a-date"), ("new_value", None)])
def test_audit_missing_values_are_fail(ctx, stand, field, value):
    original = stand.event
    def corrupt(task, action, before=None):
        original(task, action, before)
        stand.audit[-1][field] = value
    with patch.object(stand, "event", side_effect=corrupt):
        consistency.run(ctx)
    assert next(r for r in ctx.results if r.check == "events.task_created").status == "FAIL"


def test_polling_observes_late_duplicate(ctx):
    ctx.config["event_timeout"] = .05
    ctx.config["event_settle_seconds"] = .015
    calls = 0
    def events(service, *args, **kwargs):
        nonlocal calls
        calls += 1
        count = 2 if calls >= 5 else 1
        return httpx.Response(200, json=[{"task_id": 1, "action": "task_created"}] * count)
    with patch.object(ctx, "call", side_effect=events):
        notifications, audit = ctx.wait_events(1, "task_created")
    assert len(notifications) == len(audit) == 2


def test_expiry_requires_valid_token_before_waiting(ctx):
    ctx.config["services"]["directory"] = ctx.config["services"]["task"]
    ctx.config["accounts"] = {"author": {"login": "author", "password": "correct"}}
    ctx.config["expiry_fixture"] = {"max_wait_seconds": 1}
    original = ctx.client.request
    def denied(service, method, path, **kwargs):
        if service == "task" and method == "GET" and kwargs.get("token") == "a-valid-test-token":
            return httpx.Response(401), 1
        return original(service, method, path, **kwargs)
    with patch.object(ctx.client, "request", side_effect=denied):
        auth.run(ctx)
    assert next(r for r in ctx.results if r.check == "auth.expiry_lifecycle").status == "ERROR"


@pytest.mark.parametrize("after,expected", [(200, "POLICY_FAIL"), (401, "PASS"), (503, "ERROR")])
def test_revocation_compares_before_and_after(ctx, after, expected):
    ctx.config["deactivation"] = {"service": "directory", "method": "PATCH", "path": "/employees/1", "body": {"is_active": False}}
    ctx.tokens["employee"] = "initially-valid"
    with patch.object(ctx, "call", side_effect=[httpx.Response(200), httpx.Response(204), httpx.Response(after)]) as calls:
        policy.run(ctx)
    assert calls.call_args_list[0].args[1] == "GET"
    assert calls.call_args_list[1].args[1] == "PATCH"
    assert ctx.results[-1].status == expected
    assert ctx.results[-1].actual == {"before": 200, "after": after}


def test_real_expiry_lifecycle_and_signature_are_separate(config):
    import base64
    now = [100.0]
    def token(exp):
        payload = base64.urlsafe_b64encode(json.dumps({"exp": exp}).encode()).decode().rstrip("=")
        return "header." + payload + ".signature"
    regular = token(200)
    short = token(101)
    def handler(request):
        if request.url.path == "/auth/login":
            body = json.loads(request.content)
            if body["password"] != "correct":
                return httpx.Response(401)
            return httpx.Response(200, json={"access_token": short if "ttl_seconds" in body else regular})
        supplied = request.headers.get("Authorization", "")
        accepted = supplied == "Bearer " + regular or (supplied == "Bearer " + short and now[0] < 101)
        return httpx.Response(200 if accepted else 401, json=[])
    config["services"]["directory"] = "http://directory.test"
    config["accounts"] = {"author": {"login": "real", "password": "correct"}}
    config["expiry_fixture"] = {"login_body": {"ttl_seconds": 2}, "max_wait_seconds": 5}
    config["authentication_required"] = True
    client = Client(config["services"], transport=httpx.MockTransport(handler))
    context = Context(config, client, True)
    with patch.object(auth.time, "time", side_effect=lambda: now[0]), patch.object(auth.time, "sleep", side_effect=lambda wait: now.__setitem__(0, now[0] + wait)):
        auth.run(context)
    assert next(r for r in context.results if r.check == "auth.expiry_lifecycle").status == "PASS"
    assert next(r for r in context.results if r.check == "auth.signature").status == "PASS"
    assert next(r for r in context.results if r.check == "auth.expiry_lifecycle").actual["before"] == 200
    client.close()


def test_outage_timeout_is_saved_as_failure(config, tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("rk3_experiments", Path("experiments/run.py"))
    experiments = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(experiments)
    def timeout(request):
        raise httpx.ReadTimeout("no secrets should be logged")
    factory = Client
    with patch.object(experiments, "compose"), patch.object(experiments, "wait_ready"), patch.object(experiments, "Client", side_effect=lambda services, timeout_value, workers: factory(services, timeout_value, workers, transport=httpx.MockTransport(timeout))):
        experiments.outage(config, tmp_path, tmp_path / "outage")
    results = json.loads((tmp_path / "outage/results.json").read_text())["results"]
    assert len(results) == 2 and all(r["status"] == "FAIL" for r in results)
