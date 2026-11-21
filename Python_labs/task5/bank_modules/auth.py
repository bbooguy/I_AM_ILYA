import hashlib
import hmac
import secrets
from getpass import getpass

from core import Rejected, now


def digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()


class Plugin:
    def initialize(self, ctx):
        users = ctx.state.setdefault("users", {})

        def register(login):
            """register ЛОГИН — создать клиента с паролем от 8 символов."""
            login = login.strip().casefold()
            if not login or login in users:
                raise Rejected("Логин пуст или уже занят.")
            password = getpass("Пароль: ")
            if len(password) < 8 or password != getpass("Повторите пароль: "):
                raise Rejected("Пароли должны совпадать и содержать от 8 символов.")
            salt = secrets.token_hex(16)
            role = "admin" if login == ctx.config["auth"].get("admin_login") else "client"
            users[login] = {"user_id": login, "login": login, "role": role,
                            "salt": salt, "hash": digest(password, salt)}
            ctx.save()
            ctx.bus.publish("user.registered", {"user_id": login, "login": login, "role": role})

        def login(name):
            """login ЛОГИН — войти."""
            user = users.get(name.casefold())
            password = getpass("Пароль: ")
            if not user or not hmac.compare_digest(user["hash"], digest(password, user["salt"])):
                raise Rejected("Неверные учётные данные.")
            ctx.session = {key: user[key] for key in ("user_id", "role")}
            ctx.bus.publish("user.logged_in", {"user_id": user["user_id"], "ts": now()})
            return f"Роль: {user['role']}"

        def logout():
            """logout — завершить сессию."""
            ctx.session.clear()

        ctx.commands.update(register=register, login=login, logout=logout)
