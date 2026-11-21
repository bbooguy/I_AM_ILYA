from core import Rejected, amount


class Plugin:
    def initialize(self, ctx):
        settings = ctx.config["limits"]
        thresholds = [(10, amount(str(settings["daily"]))), (7, amount(str(settings["monthly"])))]

        def check(request):
            key = request.get("account_id", request.get("from"))
            for width, maximum in thresholds:
                total = sum(row["amount"] for row in ctx.state.get("ledger", ())
                            if row.get("account_id", row.get("from")) == key
                            and row["event"] in {"money.deposited", "money.withdrawn", "transfer.completed"}
                            and row["ts"][:width] == request["ts"][:width])
                if total + request["amount"] > maximum:
                    raise Rejected("Превышен дневной лимит." if width == 10 else "Превышен месячный лимит.")

        for event in ("deposit.requested", "withdrawal.requested", "transfer.requested"):
            ctx.bus.subscribe(event, check)
