import re

from core import AccountsAPI, Rejected, amount, operation


class Plugin:
    def initialize(self, ctx):
        def transfer(source, target, value):
            """transfer ОТКУДА КУДА СУММА — внешний получатель указывается как ext:ID."""
            api = ctx.registry[AccountsAPI]
            account = api.get(source, owned=True)
            cents = amount(value)
            external = target.startswith("ext:")
            request = operation(**{"from": source, "to": target}, amount=cents,
                                currency=account["currency"], fee=0,
                                user_id=ctx.user()["user_id"], external=external)
            try:
                if source == target:
                    raise Rejected("Нужны два разных счёта.")
                if external:
                    if not re.fullmatch(r"ext:[A-Za-z0-9_-]{1,40}", target):
                        raise Rejected("Неверный ID внешнего получателя.")
                else:
                    recipient = api.get(target)
                    if recipient["currency"] != account["currency"]:
                        raise Rejected("Валюты счетов должны совпадать.")
                ctx.bus.publish("transfer.requested", request)
                changes = {source: -cents-request["fee"]}
                if not external:
                    changes[target] = cents
                api.post("transfer.completed", request, changes)
            except Rejected as exc:
                ctx.bus.publish("transfer.rejected", dict(request, reason=str(exc)))
                raise
            return request["operation_id"]

        ctx.commands["transfer"] = transfer
