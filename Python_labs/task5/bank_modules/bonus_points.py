class Plugin:
    def initialize(self, ctx):
        def points():
            """points — бонусы: 1 балл за 100 единиц суммы пополнения или перевода."""
            user = ctx.user()["user_id"]
            ledger = ctx.state.get("ledger", [])
            reversed_ids = {row["original_id"] for row in ledger if row["event"] == "operation.reversed"}
            return sum(row["amount"] // 10_000 for row in ledger
                       if row.get("user_id") == user and row["operation_id"] not in reversed_ids
                       and row["event"] in {"money.deposited", "transfer.completed"})

        ctx.commands["points"] = points
