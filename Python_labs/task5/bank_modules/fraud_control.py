from core import Rejected, amount


class Plugin:
    def initialize(self, ctx):
        threshold = amount(str(ctx.config["fraud"]["threshold"]))

        def check(event, request):
            if request["amount"] >= threshold:
                reason = "Сумма достигает порога проверки."
                ctx.bus.publish("fraud.detected", dict(user_id=request["user_id"], operation=event, reason=reason))
                raise Rejected(reason)

        for event in ("deposit.requested", "withdrawal.requested", "transfer.requested"):
            ctx.bus.subscribe(event, lambda request, name=event: check(name, request))

        ctx.bus.subscribe("user.logged_in", lambda event: ctx.session.update(last_login=event["ts"]))
