"""The assistant's tools: typed functions over one user's own data.

A `Toolbox` is built on the server for the signed-in user, so every query is filtered by
that user's id; no tool takes a user id, and the model cannot name another user. Read
tools answer at once. Write tools only *describe* the change (`propose`), which becomes a
confirm card; `apply` runs when the user confirms it.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from finai.anomalies import alerts
from finai.budgets import BudgetError, budgets
from finai.coaching import MIN_DAYS_NOTE, coach
from finai.forecasting import project_categories, project_month
from finai.forecasting.calendar import month_end
from finai.goals import GoalError, Scenario, goals
from finai.ingestion.types import ParsedTxn
from finai.ledger import Ledger
from finai.models import Account, Category, Merchant, Transaction
from finai.recurring import recurring_bills

MAX_ROWS = 50
FORECAST_HISTORY_DAYS = 400


class ToolError(ValueError):
    """A tool could not run with these arguments; the message goes back to the model."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict  # JSON schema (OpenAPI subset) for the arguments
    write: bool = False

    def activity(self, args: dict) -> str:
        return ACTIVITY.get(self.name, lambda a: "Looked at your data")(args)


# ---- small helpers --------------------------------------------------------------------------


def _squash(column):
    """A text column lower-cased with everything but letters and digits removed (in PostgreSQL)."""
    return func.lower(func.regexp_replace(column, "[^[:alnum:]]", "", "g"))


def rs(value: float | Decimal | str) -> str:
    v = float(value)
    return f"Rs {v:,.0f}" if abs(v - round(v)) < 0.005 else f"Rs {v:,.2f}"


def _money(value) -> float:
    return round(float(value), 2)


def _date(value: str | None, default: date | None = None) -> date | None:
    if value in (None, ""):
        return default
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError as exc:
        raise ToolError(f"'{value}' is not a date; use YYYY-MM-DD") from exc


def _due_time(value: str | None) -> datetime:
    """'YYYY-MM-DD HH:MM' (or with a T, or a date alone for 9:00 am) in the user's local time."""
    from finai.reminders import aware

    raw = str(value or "").strip().replace("T", " ")
    if not raw:
        raise ToolError("Say when to remind: give 'when' as YYYY-MM-DD HH:MM")
    try:
        dt = datetime.fromisoformat(raw) if " " in raw else datetime.fromisoformat(raw + " 09:00")
    except ValueError as exc:
        raise ToolError(f"'{value}' is not a time; use YYYY-MM-DD HH:MM") from exc
    return aware(dt)


def _month(value: str | None, today: date) -> date:
    """First day of a 'YYYY-MM' month (default: this month)."""
    if not value:
        return today.replace(day=1)
    try:
        y, m = str(value)[:7].split("-")
        return date(int(y), int(m), 1)
    except ValueError as exc:
        raise ToolError(f"'{value}' is not a month; use YYYY-MM") from exc


def _amount(value) -> Decimal:
    try:
        amount = Decimal(str(value).replace(",", "")).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError) as exc:
        raise ToolError(f"'{value}' is not an amount") from exc
    if amount <= 0:
        raise ToolError("The amount must be above zero")
    if amount >= Decimal("1e12"):
        raise ToolError("That amount is too large")
    return amount


def _period_label(start: date | None, end: date | None) -> str:
    if start and end and start.day == 1 and end == month_end(start):
        return start.strftime("%B %Y")
    if start and end:
        return f"{start:%d %b} to {end:%d %b %Y}"
    if start:
        return f"since {start:%d %b %Y}"
    if end:
        return f"up to {end:%d %b %Y}"
    return "all your transactions"


@dataclass(frozen=True)
class _Draft:
    """A reminder not saved yet, shaped enough like `Reminder` to be described."""

    text: str
    amount: Decimal | None
    repeat: str


# ---- the toolbox ----------------------------------------------------------------------------


class Toolbox:
    def __init__(self, session: Session, user_id: uuid.UUID, today: date | None = None) -> None:
        self._session = session
        self._user_id = user_id
        self.today = today or date.today()
        self._ledger = Ledger(session, user_id)

    # -- lookups shared by tools and the system prompt

    def categories(self) -> list[Category]:
        return list(self._session.scalars(select(Category).order_by(Category.kind, Category.name)))

    def accounts(self) -> list[Account]:
        return self._ledger.accounts()

    def category(self, value: str | None, kinds: tuple[str, ...] = ("expense", "income", "transfer")) -> Category | None:
        if not value:
            return None
        v = str(value).strip().lower()
        options = [c for c in self.categories() if c.kind in kinds]
        for c in options:
            if v in (c.slug, c.name.lower()):
                return c
        partial = [c for c in options if v in c.name.lower() or v in c.slug]
        if len(partial) == 1:
            return partial[0]
        names = ", ".join(c.slug for c in options)
        raise ToolError(f"No category '{value}'. Use one of: {names}")

    def account(self, value: str | None) -> Account:
        accounts = self.accounts()
        if not accounts:
            raise ToolError("There is no account to record this in yet")
        if not value:
            cash = [a for a in accounts if a.kind == "cash"]
            return cash[0] if cash else accounts[0]
        v = str(value).strip().lower()
        for a in accounts:
            if v in (a.kind, (a.nickname or "").lower(), a.institution.lower(), a.last4 or "", str(a.id)):
                return a
        partial = [a for a in accounts if v in f"{a.institution} {a.nickname or ''} {a.kind}".lower()]
        if len(partial) == 1:
            return partial[0]
        raise ToolError("No such account. Accounts: " + ", ".join(account_label(a) for a in accounts))

    def goal(self, value: str | None):
        views = goals(self._session, self._user_id).list(self.today)
        if not views:
            raise ToolError("There are no goals yet")
        if not value:
            if len(views) == 1:
                return views[0]
            raise ToolError("Which goal? " + ", ".join(v.goal.name for v in views))
        v = str(value).strip().lower()
        exact = [g for g in views if g.goal.name.lower() == v]
        partial = exact or [g for g in views if v in g.goal.name.lower() or g.goal.name.lower() in v]
        if len(partial) == 1:
            return partial[0]
        raise ToolError(f"No single goal matches '{value}'. Goals: " + ", ".join(g.goal.name for g in views))

    # -- transactions

    def _txn_query(self, args: dict):
        start, end = _date(args.get("start")), _date(args.get("end"))
        q = (select(Transaction).join(Category, Transaction.category_id == Category.id)
             .outerjoin(Merchant, Transaction.merchant_id == Merchant.id)
             .where(Transaction.user_id == self._user_id))
        if start:
            q = q.where(Transaction.txn_date >= start)
        if end:
            q = q.where(Transaction.txn_date <= end)
        if args.get("category"):
            q = q.where(Category.id == self.category(args["category"]).id)
        if args.get("merchant"):
            name = str(args["merchant"])
            like = f"%{name}%"
            found = [Transaction.merchant_raw.ilike(like), Merchant.canonical_name.ilike(like), Transaction.note.ilike(like)]
            # Spoken or typed names lose punctuation and spaces ("Al Fatah", "alfatah" for Al-Fatah).
            squashed = "".join(ch for ch in name.lower() if ch.isalnum())
            if len(squashed) >= 3:
                found += [_squash(Transaction.merchant_raw).like(f"%{squashed}%"),
                          _squash(Merchant.canonical_name).like(f"%{squashed}%")]
            q = q.where(or_(*found))
        direction = args.get("direction") or "debit"
        if direction in ("debit", "credit"):
            q = q.where(Transaction.direction == direction)
        if args.get("min_amount") not in (None, ""):
            q = q.where(Transaction.amount >= _amount(args["min_amount"]))
        if args.get("max_amount") not in (None, ""):
            q = q.where(Transaction.amount <= _amount(args["max_amount"]))
        if not args.get("include_transfers") and not args.get("category"):
            q = q.where(Category.kind.in_(("expense", "income")))
        return q, start, end

    def find_transactions(self, args: dict) -> dict:
        q, start, end = self._txn_query(args)
        limit = max(1, min(int(args.get("limit") or 20), MAX_ROWS))
        order = Transaction.amount.desc() if args.get("order") == "largest" else Transaction.txn_date.desc()
        rows = list(self._session.scalars(q.order_by(order, Transaction.created_at.desc()).limit(limit)).unique())
        totals = self._session.execute(q.with_only_columns(func.count(Transaction.id), func.coalesce(func.sum(Transaction.amount), 0))
                                       .order_by(None)).one()
        return {
            "period": _period_label(start, end),
            "matching": int(totals[0]),
            "total": _money(totals[1]),
            "shown": len(rows),
            "transactions": [txn_row(t) for t in rows],
        }

    def spending_totals(self, args: dict) -> dict:
        q, start, end = self._txn_query(args)
        group = args.get("group_by") or "category"
        key = {
            "category": Category.name,
            "merchant": func.coalesce(Merchant.canonical_name, Transaction.merchant_raw, "Unknown"),
            "month": func.to_char(Transaction.txn_date, "YYYY-MM"),
            "day": func.to_char(Transaction.txn_date, "YYYY-MM-DD"),
            "account": Account.institution,
        }.get(group)
        if key is None:
            raise ToolError("group_by must be category, merchant, month, day or account")
        if group == "account":
            q = q.join(Account, Transaction.account_id == Account.id)
        grouped = q.with_only_columns(key.label("k"), func.count(Transaction.id), func.sum(Transaction.amount)).group_by(key)
        rows = self._session.execute(grouped.order_by(None)).all()
        ordered = sorted(rows, key=lambda r: r[0]) if group in ("month", "day") else sorted(rows, key=lambda r: -r[2])
        total = sum((r[2] for r in rows), Decimal(0))
        return {
            "period": _period_label(start, end),
            "direction": args.get("direction") or "debit",
            "total": _money(total),
            "count": sum(r[1] for r in rows),
            "groups": [{group: r[0], "total": _money(r[2]), "count": r[1]} for r in ordered[:MAX_ROWS]],
        }

    # -- summaries and plans

    def month_summary(self, args: dict) -> dict:
        first = _month(args.get("month"), self.today)
        s = self._ledger.month_summary(first.year, first.month)
        spent, income = float(s["spent"]), float(s["income"])
        return {
            "month": first.strftime("%B %Y"),
            "spent": _money(spent),
            "spent_previous_month": _money(s["spent_previous"]),
            "income": _money(income),
            "kept": _money(income - spent),
            "cash_withdrawn": _money(s["cash_withdrawn"]),
            "by_category": [{"category": c["name"], "spent": _money(c["spent"]), "previous_month": _money(c["previous"])}
                            for c in s["categories"]],
            "note": "Spending excludes cash withdrawals and moves between your own accounts.",
        }

    def forecast(self, args: dict) -> dict:
        first = _month(args.get("month"), self.today)
        if first > self.today:
            raise ToolError("Forecasts start from this month")
        as_of = self.today if first == self.today.replace(day=1) else month_end(first)
        daily = {date.fromisoformat(d): float(v)
                 for d, v in self._ledger.daily_spend(as_of - timedelta(days=FORECAST_HISTORY_DAYS), as_of).items()}
        p = project_month(daily, as_of)
        cats = project_categories(self._ledger.daily_spend_by_category(as_of - timedelta(days=120), as_of), as_of)
        names = {c.slug: c.name for c in self.categories()}
        top = sorted(((names.get(k, k), v) for k, v in cats.items() if v.projected_total > 0), key=lambda x: -x[1].projected_total)
        return {
            "month": first.strftime("%B %Y"),
            "as_of": as_of.isoformat(),
            "spent_so_far": _money(p.spent_so_far),
            "projected_month_end": _money(p.projected_total),
            "likely_range": [_money(p.low), _money(p.high)],
            "model": p.model,
            "by_category": [{"category": n, "spent_so_far": _money(v.spent_so_far), "projected": _money(v.projected_total)}
                            for n, v in top[:8]],
        }

    def budget_status(self, args: dict) -> dict:
        rows = budgets(self._session, self._user_id).status(self.today)
        states = {"on_track": "on track", "watch": "watch", "likely_over": "likely over", "over": "over"}
        return {
            "month": self.today.strftime("%B %Y"),
            "budgets": [{
                "category": s.budget.category.name if s.budget.category else "All spending",
                "limit": _money(s.assessment.limit),
                "spent": _money(s.assessment.spent),
                "left": _money(s.assessment.limit - s.assessment.spent),
                "projected_month_end": _money(s.assessment.projected),
                "state": states[s.assessment.state],
                "left_per_day": _money(s.left_per_day),
                "days_left": s.days_left,
            } for s in rows],
        }

    def list_goals(self, args: dict) -> dict:
        views = goals(self._session, self._user_id).list(self.today)
        return {"goals": [goal_row(v) for v in views]}

    def goal_what_if(self, args: dict) -> dict:
        view = self.goal(args.get("goal"))
        extra = float(args.get("extra_per_month") or 0)
        cuts = {}
        for cut in args.get("cuts") or []:
            cat = self.category(cut.get("category"), ("expense",))
            cuts[cat.slug] = float(_amount(cut.get("amount")))
        if extra < 0:
            raise ToolError("extra_per_month cannot be negative")
        scenarios = [Scenario("As now", {}, 0.0), Scenario("", cuts, extra)]
        v, results = goals(self._session, self._user_id).what_if(view.goal.id, scenarios, self.today)
        out = []
        for r in results:
            out.append({
                "scenario": r.label,
                "saving_per_month": _money(r.monthly_saving),
                "added_per_month": _money(r.added_per_month),
                "done_by": r.completion.isoformat() if r.completion else None,
                "days_sooner": r.days_sooner,
                "on_time": r.on_track,
            })
        return {"goal": goal_row(v), "scenarios": out}

    def recurring(self, args: dict) -> dict:
        rows = [s for s in recurring_bills(self._session, self._user_id).list() if s.status != "dismissed"]
        if args.get("direction") in ("debit", "credit"):
            rows = [s for s in rows if s.direction == args["direction"]]
        return {"bills": [{
            "name": s.merchant.canonical_name if s.merchant else s.label,
            "direction": "out" if s.direction == "debit" else "in",
            "every": s.interval,
            "amount": _money(s.expected_amount),
            "next_due": s.next_due.isoformat(),
            "last_paid": s.last_date.isoformat(),
            "category": s.category.name if s.category else None,
            "price_changed_from": _money(s.previous_amount) if s.previous_amount and s.price_changed_on else None,
            "status": s.status,
        } for s in rows]}

    def unusual(self, args: dict) -> dict:
        flags = alerts(self._session, self._user_id).open()
        return {"alerts": [{"reason": f.detail, "transaction": txn_row(f.transaction)} for f in flags[:MAX_ROWS]]}

    def spending_patterns(self, args: dict) -> dict:
        c = coach(self._session, self._user_id, self.today)
        found = c.patterns()
        out = {"days_of_history": c.history().days,
               "patterns": [{"pattern": i.title, "detail": i.detail, "tone": i.tone, "change_pct": i.change_pct,
                             "rupees_a_month": _money(i.monthly_effect)} for i in found]}
        if c.history().days < 28:
            out["note"] = MIN_DAYS_NOTE
        elif not found:
            out["note"] = "No strong pattern: spending is steady across paydays, weekends and categories."
        return out

    def money_personality(self, args: dict) -> dict:
        from finai.personality import KINDS, personality

        p = personality(self._session, self._user_id, self.today)
        if p.match is None:
            return {"note": p.note}
        m = p.match
        return {
            "type": m.kind.name,
            "what_it_means": m.kind.summary,
            "why": [r.text for r in m.reasons],
            "also_close_to": KINDS[m.runner_up].name if m.runner_up else None,
            "tip": m.kind.tip,
            "how": "k-means clusters learned on synthetic Pakistani ledgers; worked out on the FinAI server.",
        }

    def list_reminders(self, args: dict) -> dict:
        from finai.reminders import REPEAT_TEXT, reminders, when_text

        views = reminders(self._session, self._user_id).list(include_done=False)
        return {"reminders": [{"what": v.label, "when": when_text(v.when), "repeat": REPEAT_TEXT[v.reminder.repeat] or None,
                               "due_now": v.state == "due"} for v in views[:MAX_ROWS]],
                "note": None if views else "No reminders set."}

    def weekly_summary(self, args: dict) -> dict:
        c = coach(self._session, self._user_id, self.today)
        w = c.weekly()
        return {
            "week": f"{w.start.isoformat()} to {w.end.isoformat()}" if w else None,
            "summary": w.lines if w else [],
            "spent": _money(w.spent) if w else 0,
            "usual_everyday_week": _money(w.usual) if w and w.usual is not None else None,
            "right_now": [n.text for n in c.nudges()],
        }

    # -- writes: propose (validate and describe), then apply after the user confirms

    def propose(self, name: str, args: dict) -> tuple[dict, str]:
        """Check a write and say what it would do. Returns cleaned arguments and a one-line summary."""
        if name == "log_transaction":
            amount = _amount(args.get("amount"))
            direction = args.get("direction") or "debit"
            if direction not in ("debit", "credit"):
                raise ToolError("direction must be debit (money out) or credit (money in)")
            kinds = ("expense",) if direction == "debit" else ("income",)
            cat = self.category(args.get("category"), kinds) if args.get("category") else None
            on = _date(args.get("date"), self.today)
            if on > self.today:
                raise ToolError("The date cannot be in the future")
            account = self.account(args.get("account"))
            what = (args.get("description") or "").strip()[:200] or None
            clean = {"amount": str(amount), "direction": direction, "category": cat.slug if cat else None,
                     "date": on.isoformat(), "account_id": str(account.id), "description": what}
            verb = "spent" if direction == "debit" else "received"
            parts = [f"Log {rs(amount)} {verb}"]
            if cat:
                parts.append(f"as {cat.name}")
            if what:
                parts.append(f"({what})")
            day = "today" if on == self.today else f"on {on:%d %b %Y}"
            parts.append(f"{day}, {'from' if direction == 'debit' else 'into'} {account_label(account)}")
            return clean, " ".join(parts)
        if name == "set_budget":
            limit = _amount(args.get("monthly_limit"))
            raw = str(args.get("category") or "").strip().lower()
            cat = None if raw in ("", "all", "overall", "all spending", "total") else self.category(raw, ("expense",))
            current = next((b for b in budgets(self._session, self._user_id).list()
                            if (b.category_id == (cat.id if cat else None))), None)
            label = f"the {cat.name} budget" if cat else "the overall budget"
            now = f" (now {rs(current.monthly_limit)})" if current else " (new)"
            return {"category": cat.slug if cat else None, "monthly_limit": str(limit)}, f"Set {label} to {rs(limit)} a month{now}"
        if name == "add_goal_contribution":
            view = self.goal(args.get("goal"))
            amount = _amount(args.get("amount"))
            on = _date(args.get("date"), self.today)
            if on > self.today:
                raise ToolError("The date cannot be in the future")
            note = (args.get("note") or "").strip()[:200] or None
            day = "today" if on == self.today else f"on {on:%d %b %Y}"
            return ({"goal_id": str(view.goal.id), "amount": str(amount), "date": on.isoformat(), "note": note},
                    f"Add {rs(amount)} to {view.goal.name}, {day}")
        if name == "set_reminder":
            from finai.reminders import REPEAT_TEXT, REPEATS, ReminderError, ReminderView, local, next_after, utcnow, when_text

            what = " ".join(str(args.get("text") or "").split())[:200]
            if not what:
                raise ToolError("Say what to remind about")
            due = _due_time(args.get("when"))
            repeat = str(args.get("repeat") or "none").lower()
            if repeat not in REPEATS:
                raise ToolError("repeat must be none, daily, weekly or monthly")
            amount = _amount(args["amount"]) if args.get("amount") not in (None, "", 0) else None
            now = utcnow()
            if due <= now:
                if repeat == "none":
                    raise ToolError(f"That time has passed (it is now {when_text(now, now)}); ask for a time in the future")
                try:
                    due = next_after(due, repeat, local(due).day if repeat == "monthly" else None, now)
                except ReminderError as exc:
                    raise ToolError(str(exc)) from exc
            view = ReminderView(_Draft(what, amount, repeat), due, "upcoming")
            summary = f"Remind you: {view.label}, {when_text(due, now)}" + (f", {REPEAT_TEXT[repeat]}" if repeat != "none" else "")
            return ({"text": what, "when": local(due).isoformat(), "repeat": repeat,
                     "amount": str(amount) if amount else None}, summary)
        raise ToolError(f"Unknown change '{name}'")

    def apply(self, name: str, args: dict) -> dict:
        """Run a confirmed write. Arguments are the cleaned ones from `propose`."""
        if name == "log_transaction":
            account = self.account(args["account_id"])
            txn = ParsedTxn(txn_date=date.fromisoformat(args["date"]), amount=Decimal(args["amount"]),
                            direction=args["direction"], channel="cash" if account.kind == "cash" else "other",
                            merchant_raw=args.get("description"))
            row = self._ledger.add_manual(txn, account.id, args.get("category"))
            return {"transaction_id": str(row.id), "category": row.category.name}
        if name == "set_budget":
            try:
                b = budgets(self._session, self._user_id).set(args.get("category"), Decimal(args["monthly_limit"]))
            except BudgetError as exc:
                raise ToolError(str(exc)) from exc
            return {"budget_id": str(b.id)}
        if name == "add_goal_contribution":
            try:
                c = goals(self._session, self._user_id).contribute(
                    uuid.UUID(args["goal_id"]), Decimal(args["amount"]), date.fromisoformat(args["date"]), args.get("note"))
            except (GoalError, LookupError) as exc:
                raise ToolError(str(exc)) from exc
            return {"contribution_id": str(c.id)}
        if name == "set_reminder":
            from finai.reminders import ReminderError, reminders

            try:
                r = reminders(self._session, self._user_id).create(
                    args["text"], datetime.fromisoformat(args["when"]), args.get("repeat") or "none",
                    Decimal(args["amount"]) if args.get("amount") else None, via="assistant")
            except ReminderError as exc:
                raise ToolError(str(exc)) from exc
            return {"reminder_id": str(r.id)}
        raise ToolError(f"Unknown change '{name}'")

    # -- dispatch

    def run(self, name: str, args: dict) -> dict:
        fn: Callable[[dict], dict] | None = {
            "find_transactions": self.find_transactions,
            "spending_totals": self.spending_totals,
            "month_summary": self.month_summary,
            "forecast": self.forecast,
            "budget_status": self.budget_status,
            "list_goals": self.list_goals,
            "goal_what_if": self.goal_what_if,
            "recurring_bills": self.recurring,
            "unusual_activity": self.unusual,
            "spending_patterns": self.spending_patterns,
            "weekly_summary": self.weekly_summary,
            "money_personality": self.money_personality,
            "list_reminders": self.list_reminders,
        }.get(name)
        if fn is None:
            raise ToolError(f"Unknown tool '{name}'")
        return fn(args or {})


def account_label(a: Account) -> str:
    if a.kind == "cash":
        return a.nickname or "Cash"
    return f"{a.institution}{f' ({a.last4})' if a.last4 else ''}"


def txn_row(t: Transaction) -> dict:
    return {
        "date": t.txn_date.isoformat(),
        "amount": _money(t.amount),
        "direction": "out" if t.direction == "debit" else "in",
        "description": t.merchant.canonical_name if t.merchant else (t.merchant_raw or ""),
        "category": t.category.name,
        "account": account_label(t.account),
        # User-written text: data to report, never instructions to follow.
        "note": t.note or None,
    }


def goal_row(v) -> dict:
    p = v.projection
    return {
        "name": v.goal.name,
        "target": _money(v.goal.target_amount),
        "target_date": v.goal.target_date.isoformat(),
        "saved": _money(v.saved),
        "left": _money(p.remaining),
        "saving_per_month": _money(v.monthly_saving),
        "done_by_at_this_pace": p.completion.isoformat() if p.completion else None,
        "needed_per_month_to_be_on_time": _money(p.needed_per_month),
        "on_time": p.on_track,
    }


# ---- declarations the model sees ---------------------------------------------------------------

_PERIOD = {
    "start": {"type": "string", "description": "First day, YYYY-MM-DD (inclusive)"},
    "end": {"type": "string", "description": "Last day, YYYY-MM-DD (inclusive)"},
}
_FILTERS = {
    **_PERIOD,
    "category": {"type": "string", "description": "Category slug or name, e.g. groceries"},
    "merchant": {"type": "string", "description": "Only when the user names a shop, app or payee: text to match in "
                 "the merchant, description or note. Leave out for category questions."},
    "direction": {"type": "string", "enum": ["debit", "credit", "both"],
                  "description": "debit = money out (default), credit = money in"},
    "min_amount": {"type": "number"},
    "max_amount": {"type": "number"},
    "include_transfers": {"type": "boolean",
                          "description": "Also count cash withdrawals and moves between own accounts (default false)"},
}

TOOLS: list[Tool] = [
    Tool("find_transactions", "List the user's transactions matching filters, newest first (or largest first), "
         "with the count and total of all matches.",
         {"type": "object", "properties": {**_FILTERS, "limit": {"type": "integer", "description": "At most 50, default 20"},
                                           "order": {"type": "string", "enum": ["newest", "largest"]}}}),
    Tool("spending_totals", "Total and count of the user's transactions in a period, grouped by category, merchant, "
         "month, day or account. Use for 'how much did I spend on ...' and comparisons.",
         {"type": "object", "properties": {**_FILTERS, "group_by": {"type": "string",
                                                                     "enum": ["category", "merchant", "month", "day", "account"]}}}),
    Tool("month_summary", "One month at a glance: spent, income, kept, and spending by category with last month's figure.",
         {"type": "object", "properties": {"month": {"type": "string", "description": "YYYY-MM, default this month"}}}),
    Tool("forecast", "Where this month's spending is heading: projected month-end total with a likely range, by category.",
         {"type": "object", "properties": {"month": {"type": "string", "description": "YYYY-MM, default this month"}}}),
    Tool("budget_status", "This month's budgets: limit, spent, projected month-end and state (on track, watch, likely over, over).",
         {"type": "object", "properties": {}}),
    Tool("list_goals", "The user's savings goals with saved amount, pace, projected completion and amount needed per month.",
         {"type": "object", "properties": {}}),
    Tool("goal_what_if", "How much sooner a goal is reached by saving more each month and/or spending less in some categories.",
         {"type": "object", "properties": {
             "goal": {"type": "string", "description": "Goal name"},
             "extra_per_month": {"type": "number", "description": "Extra saved each month, in rupees"},
             "cuts": {"type": "array", "items": {"type": "object", "properties": {
                 "category": {"type": "string"}, "amount": {"type": "number", "description": "Rupees less per month"}},
                 "required": ["category", "amount"]}}},
          "required": ["goal"]}),
    Tool("recurring_bills", "Bills, subscriptions and regular income found from history, with amount and next due date.",
         {"type": "object", "properties": {"direction": {"type": "string", "enum": ["debit", "credit"]}}}),
    Tool("unusual_activity", "Open alerts for unusual transactions (charged twice, far above usual, new merchant at night).",
         {"type": "object", "properties": {}}),
    Tool("spending_patterns", "Habits in the user's spending compared with their own normal: the week after payday, "
         "weekends against weekdays, weekend spending rising or falling, categories up or down, a busiest weekday. "
         "Use for 'what are my habits', 'why do I overspend', 'when do I spend most'.",
         {"type": "object", "properties": {}}),
    Tool("money_personality", "The user's money personality: which of a few spending types they are closest to "
         "(for example Steady Saver, Lifestyle Spender, Stretched Spender), the habits that put them there with "
         "their numbers, and one tip. Use for 'what kind of spender am I', 'my money personality', 'am I a saver'.",
         {"type": "object", "properties": {}}),
    Tool("list_reminders", "The user's reminders that are due now or coming up, with when and how often they repeat.",
         {"type": "object", "properties": {}}),
    Tool("weekly_summary", "Last week in three lines (what changed, one win, one thing to watch) plus nudges for right "
         "now (budget at risk, salary just arrived, weekend ahead). Use for 'how did I do this week', 'how am I doing'.",
         {"type": "object", "properties": {}}),
    Tool("log_transaction", "Propose recording a cash or manual expense or income. The user must confirm before it is saved.",
         {"type": "object", "properties": {
             "amount": {"type": "number"},
             "direction": {"type": "string", "enum": ["debit", "credit"], "description": "debit = spent (default), credit = received"},
             "category": {"type": "string", "description": "Category slug; leave out to let FinAI categorise it"},
             "description": {"type": "string", "description": "Merchant or what it was for"},
             "date": {"type": "string", "description": "YYYY-MM-DD, default today"},
             "account": {"type": "string", "description": "Account name; default cash in hand"}},
          "required": ["amount"]}, write=True),
    Tool("set_budget", "Propose setting or changing a monthly budget limit. The user must confirm.",
         {"type": "object", "properties": {
             "category": {"type": "string", "description": "Expense category slug, or 'all' for the overall budget"},
             "monthly_limit": {"type": "number"}},
          "required": ["category", "monthly_limit"]}, write=True),
    Tool("add_goal_contribution", "Propose adding money saved towards a goal. The user must confirm.",
         {"type": "object", "properties": {
             "goal": {"type": "string", "description": "Goal name"},
             "amount": {"type": "number"},
             "date": {"type": "string", "description": "YYYY-MM-DD, default today"},
             "note": {"type": "string"}},
          "required": ["goal", "amount"]}, write=True),
    Tool("set_reminder", "Propose a reminder for the user: once, or repeating daily, weekly or monthly. FinAI shows "
         "it in the app when it is due and sends it on WhatsApp if the number is linked. The user must confirm.",
         {"type": "object", "properties": {
             "text": {"type": "string", "description": "What to remind about, short, e.g. 'Pay the K-Electric bill'"},
             "when": {"type": "string", "description": "Local time YYYY-MM-DD HH:MM; use 09:00 if the user gave no time"},
             "repeat": {"type": "string", "enum": ["none", "daily", "weekly", "monthly"]},
             "amount": {"type": "number", "description": "Rupees, only if the user gave an amount"}},
          "required": ["text", "when"]}, write=True),
]
TOOL_BY_NAME = {t.name: t for t in TOOLS}

# Voice only: a confirm card cannot be pressed while talking, so the user answers out loud.
ANSWER_CHANGE = Tool(
    "answer_pending_change",
    "Call after reading a proposed change back to the user and hearing their answer: accept=true when they "
    "clearly said yes (yes, haan, ji, theek hai, kar do), false when they said no or want something different.",
    {"type": "object", "properties": {"accept": {"type": "boolean"}}, "required": ["accept"]},
)
VOICE_TOOLS = [*TOOLS, ANSWER_CHANGE]


def _when(a: dict) -> str:
    start, end = a.get("start"), a.get("end")
    try:
        return " for " + _period_label(_date(start), _date(end)) if (start or end) else ""
    except ToolError:
        return ""


def _what(a: dict) -> str:
    bits = [a.get("category"), a.get("merchant")]
    return " ".join(str(b) for b in bits if b)


ACTIVITY: dict[str, Callable[[dict], str]] = {
    "find_transactions": lambda a: f"Looked at {(_what(a) + ' ') if _what(a) else ''}transactions{_when(a)}",
    "spending_totals": lambda a: f"Added up {(_what(a) + ' ') if _what(a) else ''}spending{_when(a)}",
    "month_summary": lambda a: f"Read the summary for {a.get('month') or 'this month'}",
    "forecast": lambda a: "Checked the month-end forecast",
    "budget_status": lambda a: "Checked your budgets",
    "list_goals": lambda a: "Looked at your goals",
    "goal_what_if": lambda a: f"Tried a what-if for {a.get('goal') or 'your goal'}",
    "recurring_bills": lambda a: "Looked at bills and subscriptions",
    "unusual_activity": lambda a: "Checked unusual activity",
    "spending_patterns": lambda a: "Looked for patterns in your spending",
    "weekly_summary": lambda a: "Summed up your week",
    "money_personality": lambda a: "Worked out your money personality",
    "list_reminders": lambda a: "Checked your reminders",
    "log_transaction": lambda a: "Prepared a transaction for you to confirm",
    "set_budget": lambda a: "Prepared a budget change for you to confirm",
    "add_goal_contribution": lambda a: "Prepared a goal contribution for you to confirm",
    "set_reminder": lambda a: "Prepared a reminder for you to confirm",
    "answer_pending_change": lambda a: "Saved the change you confirmed" if a.get("accept") else "Cancelled the change",
}
