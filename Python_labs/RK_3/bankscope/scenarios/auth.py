import base64
import json
import time
from uuid import uuid4


def expired_jwt():
    def segment(data):
        return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")
    return segment({"alg": "HS256", "typ": "JWT"}) + "." + segment({"sub": "rk3", "exp": 1}) + ".invalid"


def run(ctx):
    for label, token in (("missing", None), ("corrupt", "broken.jwt"), ("expired_claim_untrusted", expired_jwt())):
        def check(label=label, token=token):
            response, _ = ctx.client.request("task", "GET", ctx.path("tasks"), token=token)
            ctx.add(2, f"auth.{label}", "PASS" if response.status_code == 401 else "FAIL",
                    "401 без действительного JWT", response.status_code,
                    recommendation="Проверять подпись и срок JWT до чтения задач.")
        ctx.case(2, f"auth.{label}", "401", check)

    expired_token = ctx.config.get("expired_token")
    if expired_token:
        ctx.secrets.append(expired_token)
        def expired():
            response, _ = ctx.client.request("task", "GET", ctx.path("tasks"), token=expired_token)
            ctx.add(2, "auth.expired_signed", "PASS" if response.status_code == 401 else "FAIL",
                    "401 для подписанного истёкшего JWT", response.status_code)
        ctx.case(2, "auth.expired_signed", "Проверка срока JWT", expired)
    elif not ctx.config.get("expiry_fixture"):
        ctx.add(2, "auth.expired_signed", "SKIP", "Подписанный истёкший JWT",
                "Токен с корректной подписью и истёкшим exp не предоставлен")

    directory = ctx.config.get("directory_service", "directory")
    if directory not in ctx.config["services"]:
        ctx.add(2, "auth.login", "SKIP", "Вход с верным и неверным паролем",
                "Directory отсутствует в конфигурации фактического стенда")
        return
    accounts = ctx.config.get("accounts", {})
    if not accounts:
        ctx.add(2, "auth.login", "SKIP", "Вход существующего пользователя", "Не заданы тестовые учётные записи")
        return
    for role, account in accounts.items():
        def login(role=role, account=account):
            response = ctx.call(directory, "POST", ctx.path("login"), role=role,
                                json={"login": account["login"], "password": account["password"]})
            token = response.json().get("access_token") if response.status_code == 200 else None
            if token:
                ctx.secrets.append(token)
                probe, _ = ctx.client.request("task", "GET", ctx.path("tasks"), token=token)
                if probe.status_code != 200:
                    ctx.add(2, f"login.{role}", "FAIL", "Выданный JWT открывает защищённый маршрут", probe.status_code)
                    return
                ctx.tokens[role] = token
                ctx.secrets.append(token)
            ctx.add(2, f"login.{role}", "PASS" if token else "FAIL", "JWT при верных данных", response.status_code)
        ctx.case(2, f"login.{role}", "JWT при верных данных", login, mutates=True)
    def wrong_password():
        response = ctx.call(directory, "POST", ctx.path("login"), json={"login": next(iter(accounts.values()))["login"], "password": "wrong-" + uuid4().hex})
        ctx.add(2, "login.wrong", "PASS" if response.status_code in (400, 401, 403) else "FAIL",
                "Отказ входа", response.status_code)
    ctx.case(2, "login.wrong", "Неверные данные отклоняются", wrong_password, mutates=True)

    fixture = ctx.config.get("expiry_fixture")
    if fixture:
        def expiry_lifecycle():
            account = accounts[fixture.get("role", "author")]
            response = ctx.call(directory, "POST", ctx.path("login"),
                                json={**account, **fixture.get("login_body", {})})
            if response.status_code != 200:
                raise ValueError("Short-lived login failed")
            token = response.json()["access_token"]
            ctx.secrets.append(token)
            before, _ = ctx.client.request("task", "GET", ctx.path("tasks"), token=token)
            if before.status_code != 200:
                raise ValueError("Token was not valid before expiry")
            payload = json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))
            wait = payload["exp"] - time.time() + fixture.get("clock_margin", .2)
            if not 0 < wait <= fixture.get("max_wait_seconds", 10):
                raise ValueError("Expiry fixture outside bounded waiting window")
            time.sleep(wait)
            after, _ = ctx.client.request("task", "GET", ctx.path("tasks"), token=token)
            ctx.add(2, "auth.expiry_lifecycle", "PASS" if after.status_code == 401 else "FAIL",
                    "Выданный сервером JWT: 200 до exp, 401 после exp",
                    {"before": before.status_code, "after": after.status_code, "wait_seconds": round(wait, 3)})
        ctx.case(2, "auth.expiry_lifecycle", "Реальное истечение JWT", expiry_lifecycle, mutates=True)

    token = ctx.tokens.get("author")
    if token and ctx.config.get("authentication_required"):
        def corrupt_signature():
            parts = token.split(".")
            if len(parts) != 3 or not parts[2]:
                raise ValueError("Issued value is not a JWT")
            signature = ("A" if parts[2][0] != "A" else "B") + parts[2][1:]
            corrupted = ".".join([parts[0], parts[1], signature])
            response, _ = ctx.client.request("task", "GET", ctx.path("tasks"), token=corrupted)
            ctx.add(2, "auth.signature", "PASS" if response.status_code == 401 else "FAIL",
                    "401 после изменения подписи действующего JWT", response.status_code)
        ctx.case(2, "auth.signature", "Проверка подписи JWT", corrupt_signature)
