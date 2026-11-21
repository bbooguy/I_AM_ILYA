import csv
import json
from datetime import date

from core import AccountsAPI, Rejected, money, operation


class Plugin:
    def initialize(self, ctx):
        def rows(key, start="-", end="-", kind="-"):
            ctx.registry[AccountsAPI].get(key, owned=True)
            lower = date.min if start == "-" else date.fromisoformat(start)
            upper = date.max if end == "-" else date.fromisoformat(end)
            if lower > upper:
                raise Rejected("Начало периода позже окончания.")
            return [
                dict(id=row["operation_id"], date=row["ts"], event=row["event"],
                     change=money(row["changes"][key]), currency=row["currency"])
                for row in ctx.state.get("ledger", ())
                if key in row["changes"] and lower <= date.fromisoformat(row["ts"][:10]) <= upper
                and (kind == "-" or row["event"] == kind)
            ]

        def statement(key, start="-", end="-", kind="-"):
            """statement СЧЁТ [ОТ] [ДО] [СОБЫТИЕ] — даты ГГГГ-ММ-ДД, пропуск «-»."""
            return "\n".join(" | ".join(row.values()) for row in rows(key, start, end, kind)) or "Операций нет."

        def export(key, format, path, start="-", end="-", kind="-"):
            """export СЧЁТ csv|json ФАЙЛ [ОТ] [ДО] [СОБЫТИЕ]."""
            data = rows(key, start, end, kind)
            if format not in {"csv", "json"}:
                raise Rejected("Поддерживаются csv и json.")
            with open(path, "x", encoding="utf-8", newline="") as output:
                if format == "json":
                    json.dump(data, output, ensure_ascii=False, indent=2)
                else:
                    writer = csv.DictWriter(output, ["id", "date", "event", "change", "currency"])
                    writer.writeheader()
                    writer.writerows(data)
            return f"Записей: {len(data)}"

        def reverse(identifier, reason):
            """reverse ID ПРИЧИНА — откат операции администратором."""
            user = ctx.user()
            if user["role"] != "admin":
                raise Rejected("Доступно администратору.")
            ledger = ctx.state.get("ledger", [])
            match = next((row for row in ledger if row["operation_id"] == identifier), None)
            if not match or match["event"] == "operation.reversed" or match.get("external"):
                raise Rejected("Операция недоступна для отката.")
            if any(row.get("original_id") == identifier for row in ledger):
                raise Rejected("Операция уже отменена.")
            reversal = operation(original_id=identifier, reason=reason, amount=match["amount"],
                                 currency=match["currency"], user_id=user["user_id"])
            ctx.bus.publish("operation.reversal_requested", {
                "operation": reversal,
                "changes": {key: -delta for key, delta in match["changes"].items()},
            })
            return reversal["operation_id"]

        ctx.commands.update(statement=statement, export=export, reverse=reverse)
