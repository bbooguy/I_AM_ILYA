from uuid import uuid4

from core import AccountsAPI, Rejected, money


class Accounts:
    def __init__(self, ctx):
        self.ctx = ctx
        self.items = ctx.state.setdefault("accounts", {})

    def get(self, account_id, owned=False):
        user = self.ctx.user()
        account = self.items.get(account_id)
        if not account or (owned and account["owner_id"] != user["user_id"] and user["role"] != "admin"):
            raise Rejected("Счёт недоступен.")
        return account

    def post(self, event, operation, changes):
        accounts = {key: self.get(key) for key in changes}
        for key, account in accounts.items():
            if account["closed"] or account["balance"] + changes[key] < 0:
                raise Rejected("Счёт закрыт или недостаточно средств.")
        ledger = self.ctx.state.setdefault("ledger", [])
        for key, delta in changes.items():
            accounts[key]["balance"] += delta
        record = dict(operation, event=event, changes=changes)
        ledger.append(record)
        try:
            self.ctx.save()
        except Exception:
            ledger.pop()
            for key, delta in changes.items():
                accounts[key]["balance"] -= delta
            raise
        self.ctx.bus.publish(event, record)

    def open(self, kind="current", currency="RUB"):
        """open [current|savings] [RUB|USD|EUR] — открыть счёт."""
        currency = currency.upper()
        if kind not in {"current", "savings"} or currency not in {"RUB", "USD", "EUR"}:
            raise Rejected("Неверный тип счёта или валюта.")
        key = uuid4().hex[:12]
        payload = dict(account_id=key, owner_id=self.ctx.user()["user_id"], type=kind, currency=currency)
        self.items[key] = dict(payload, balance=0, closed=False)
        self.ctx.save()
        self.ctx.bus.publish("account.opened", payload)
        return key

    def close(self, key):
        """close СЧЁТ — закрыть счёт с нулевым балансом."""
        account = self.get(key, owned=True)
        if account["closed"] or account["balance"]:
            raise Rejected("Счёт уже закрыт или его баланс ненулевой.")
        account["closed"] = True
        self.ctx.save()
        self.ctx.bus.publish("account.closed", {"account_id": key})

    def balance(self, key):
        """balance СЧЁТ — показать остаток."""
        account = self.get(key, owned=True)
        return f"{money(account['balance'])} {account['currency']}"

    def listing(self):
        """accounts — показать свои счета."""
        owner = self.ctx.user()["user_id"]
        return "\n".join(f"{key} {item['type']} {item['currency']} {money(item['balance'])}"
                         f"{' (закрыт)' if item['closed'] else ''}"
                         for key, item in self.items.items() if item["owner_id"] == owner) or "Счетов нет."


class Plugin:
    def initialize(self, ctx):
        service = Accounts(ctx)
        ctx.registry[AccountsAPI] = service
        ctx.bus.subscribe("operation.reversal_requested", lambda request: service.post(
            "operation.reversed", request["operation"], request["changes"]
        ))
        ctx.commands.update(open=service.open, close=service.close,
                            balance=service.balance, accounts=service.listing)
