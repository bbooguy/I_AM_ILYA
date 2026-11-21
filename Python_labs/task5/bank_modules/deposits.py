from core import AccountsAPI, amount, operation


class Plugin:
    def initialize(self, ctx):
        def execute(key, value):
            """deposit СЧЁТ СУММА."""
            accounts = ctx.registry[AccountsAPI]
            account = accounts.get(key, owned=True)
            cents = amount(value)
            request = operation(account_id=key, amount=cents,
                                currency=account["currency"], user_id=ctx.user()["user_id"])
            ctx.bus.publish("deposit.requested", request)
            accounts.post("money.deposited", request, {key: cents})
            return request["operation_id"]

        ctx.commands["deposit"] = execute
