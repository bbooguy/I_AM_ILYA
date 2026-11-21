class Plugin:
    def initialize(self, ctx):
        channels = ctx.config["notifications"]["channels"]
        events = (
            "user.registered", "account.opened", "account.closed", "money.deposited",
            "money.withdrawn", "transfer.completed", "transfer.rejected",
            "fraud.detected", "operation.reversed",
        )

        def notify(event, record):
            identifier = record.get("operation_id", record.get("account_id", record.get("user_id", "")))
            for channel in channels:
                label = "log" if channel == "log" else f"{channel}, имитация"
                print(f"[{label}] {event} {identifier}")

        for event in events:
            ctx.bus.subscribe(event, lambda record, name=event: notify(name, record))
