from decimal import Decimal, ROUND_HALF_UP


class Plugin:
    def initialize(self, ctx):
        rate = Decimal(str(ctx.config["fees"]["percent"])) / 100
        if not 0 <= rate <= 1:
            raise ValueError("Процент комиссии должен быть от 0 до 100.")

        def quote(request):
            request["fee"] = int((request["amount"] * rate).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

        def notify(record):
            if record["fee"]:
                ctx.bus.publish("fee.charged", dict(operation_id=record["operation_id"],
                                account_id=record["from"], fee=record["fee"], ts=record["ts"]))

        ctx.bus.subscribe("transfer.requested", quote)
        ctx.bus.subscribe("transfer.completed", notify)
