from core import Rejected, now


class Plugin:
    def initialize(self, ctx):
        records = ctx.state.setdefault("audit", [])

        def log(event, payload):
            records.append(dict(event=event, ts=now(), actor=ctx.session.get("user_id"), payload=dict(payload)))
            ctx.save()

        def audit():
            """audit — последние 20 событий для администратора."""
            if ctx.user()["role"] != "admin":
                raise Rejected("Доступно администратору.")
            return "\n".join(f"{row['ts']} {row['event']} {row['actor'] or '—'}"
                             for row in records[-20:]) or "Журнал пуст."

        ctx.bus.subscribe("*", log)
        ctx.commands["audit"] = audit
