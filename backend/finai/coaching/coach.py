"""Proactive coaching: a three-line weekly summary and nudges at the moment of risk.

Pure functions: they take the user's history, patterns, budgets and bills (already read from the
database by `finai.coaching.Coach`) and return the words to show in the app or send on WhatsApp.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from finai.coaching.patterns import FIXED, History, Insight, pct, rs, times

WIN_RATIO = 0.15  # a category at least this much under its usual week counts as a win
MIN_WIN = 500.0


@dataclass(frozen=True)
class BudgetLine:
    category: str  # display name ("All spending" for the overall budget)
    slug: str | None
    state: str  # on_track, watch, likely_over, over
    limit: float
    spent: float
    projected: float
    left_per_day: float
    days_left: int


@dataclass(frozen=True)
class BillLine:
    name: str
    amount: float
    due: date


@dataclass(frozen=True)
class GoalLine:
    name: str
    on_track: bool


@dataclass(frozen=True)
class WeeklySummary:
    start: date  # Monday
    end: date  # Sunday
    spent: float  # everything spent in the week
    everyday: float  # everyday spending (no rent, bills, fees...)
    usual: float | None  # everyday spending in a usual week (average of up to four weeks before)
    top_category: str | None
    changed: str  # line 1: what changed
    win: str  # line 2: one win
    watch: str  # line 3: one thing to watch

    @property
    def lines(self) -> list[str]:
        return [self.changed, self.win, self.watch]

    def text(self) -> str:
        return "\n".join(self.lines)


@dataclass(frozen=True)
class Nudge:
    key: str  # stable id, so the same nudge is not sent twice
    kind: str  # budget, payday, weekend, bills
    level: str  # warning (money at risk now) or heads_up
    text: str


def last_week(today: date) -> tuple[date, date]:
    """The most recent complete Monday-to-Sunday week before today."""
    end = today - timedelta(days=today.weekday() + 1)
    return end - timedelta(days=6), end


def _span(start: date, end: date) -> str:
    if start.month == end.month:
        return f"{start.day}-{end.day} {end:%b}"
    return f"{start.day} {start:%b}-{end.day} {end:%b}"


def weekly_summary(h: History, today: date, patterns: list[Insight], budgets: list[BudgetLine],
                   bills: list[BillLine], goals: list[GoalLine], unusual_last_week: int) -> WeeklySummary | None:
    """Three lines about last week: what changed, one win, one thing to watch. None with no data at all."""
    start, end = last_week(today)
    spent = h.total(start, end)
    everyday = h.total(start, end, everyday_only=True)
    weeks = [(start - timedelta(days=7 * k), start - timedelta(days=7 * k - 6)) for k in range(1, 5)]
    weeks = [(a, b) for a, b in weeks if a >= h.start]
    if not weeks and spent == 0:
        return None
    usual = sum(h.total(a, b, everyday_only=True) for a, b in weeks) / len(weeks) if weeks else None

    by_cat = {s: h.total(start, end, s) for s in h.daily}
    usual_cat = {s: sum(h.total(a, b, s) for a, b in weeks) / len(weeks) for s in h.daily} if weeks else {}
    top = max((s for s in by_cat if s not in FIXED and by_cat[s] > 0), key=lambda s: by_cat[s], default=None)

    # 1. What changed
    changed = f"Last week ({_span(start, end)}) you spent {rs(spent)}"
    if usual and usual > 0:
        ratio = everyday / usual
        if abs(ratio - 1) < 0.05:
            changed += f"; everyday spending ({rs(everyday)}) was about the same as a usual week"
        else:
            changed += (f"; everyday spending was {rs(everyday)}, {abs(pct(ratio))}% "
                        f"{'more' if ratio > 1 else 'less'} than a usual week")
    if top:
        changed += f". Most went on {h.name(top).lower()} ({rs(by_cat[top])})."
    else:
        changed += "."

    # 2. One win
    win = None
    drops = sorted(((usual_cat[s] - by_cat[s], s) for s in usual_cat
                    if s not in FIXED and usual_cat[s] > 0 and by_cat[s] <= usual_cat[s] * (1 - WIN_RATIO)
                    and usual_cat[s] - by_cat[s] >= MIN_WIN), reverse=True)
    if drops:
        saved, s = drops[0]
        win = f"Win: {h.name(s).lower()} was {rs(saved)} lower than a usual week."
    elif usual and everyday < usual:
        win = f"Win: you spent {rs(usual - everyday)} less than a usual week."
    elif any(g.on_track for g in goals):
        g = next(g for g in goals if g.on_track)
        win = f"Win: you are on track for your {g.name} goal."
    elif budgets and all(b.state == "on_track" for b in budgets):
        win = "Win: every budget is on track."
    elif unusual_last_week == 0 and spent > 0:
        win = "Win: no unusual charges last week."
    else:
        good = next((p for p in patterns if p.tone == "good"), None)
        win = f"Win: {good.detail[0].lower()}{good.detail[1:]}" if good else "Win: you kept your spending in view - that is the habit that counts."

    # 3. One thing to watch
    watch = None
    risky = sorted((b for b in budgets if b.state in ("over", "likely_over")), key=lambda b: b.state != "over")
    if risky:
        b = risky[0]
        if b.state == "over":
            watch = f"Watch: {b.category} is already {rs(b.spent - b.limit)} over its {rs(b.limit)} budget."
        else:
            watch = (f"Watch: {b.category} is heading for {rs(b.projected)} against {rs(b.limit)}; "
                     f"keep to {rs(max(b.left_per_day, 0))} a day to stay within it.")
    if watch is None and usual_cat:
        rises = sorted(((by_cat[s] - usual_cat[s], s) for s in usual_cat
                        if s not in FIXED and usual_cat[s] > 0 and by_cat[s] >= usual_cat[s] * 1.3
                        and by_cat[s] - usual_cat[s] >= 1000), reverse=True)
        if rises:
            extra, s = rises[0]
            watch = (f"Watch: {h.name(s).lower()} was {abs(pct(by_cat[s] / usual_cat[s]))}% above a usual week "
                     f"({rs(by_cat[s])} against {rs(usual_cat[s])}).")
    if watch is None:
        due = sorted((b for b in bills if today <= b.due <= today + timedelta(days=6)), key=lambda b: b.due)
        if due:
            names = ", ".join(b.name for b in due[:3]) + (" and more" if len(due) > 3 else "")
            watch = (f"Watch: {len(due)} {'bill is' if len(due) == 1 else 'bills are'} due this week, "
                     f"{rs(sum(b.amount for b in due))} in all ({names}).")
    if watch is None:
        p = next((p for p in patterns if p.tone == "watch"), None)
        watch = f"Watch: {p.detail[0].lower()}{p.detail[1:]}" if p else "Watch: nothing pressing this week."

    return WeeklySummary(start, end, round(spent, 2), round(everyday, 2), round(usual, 2) if usual is not None else None,
                         top, changed, win, watch)


def nudges(h: History, today: date, patterns: list[Insight], budgets: list[BudgetLine],
           bills: list[BillLine]) -> list[Nudge]:
    """Messages for right now: a budget at risk, payday just arrived, a weekend ahead, bills bunching up."""
    out: list[Nudge] = []
    month = f"{today:%Y-%m}"

    for b in budgets:
        key = f"nudge:budget:{b.slug or 'all'}:{month}:{b.state}"
        if b.state == "over":
            out.append(Nudge(key, "budget", "warning",
                             f"{b.category} is {rs(b.spent - b.limit)} over its {rs(b.limit)} budget with "
                             f"{b.days_left} days to go. Anything more there this month adds to the overspend."))
        elif b.state == "likely_over":
            out.append(Nudge(key, "budget", "warning",
                             f"{b.category} is heading for {rs(b.projected)} against a {rs(b.limit)} limit. "
                             f"Keep to {rs(max(b.left_per_day, 0))} a day for the next {b.days_left} days to stay within it."))
        elif b.state == "watch":
            out.append(Nudge(key, "budget", "heads_up",
                             f"{b.category} is running ahead of its usual pace ({rs(b.spent)} of {rs(b.limit)} so far). "
                             f"{rs(max(b.left_per_day, 0))} a day keeps it on track."))

    pay = next((p for p in patterns if p.kind == "payday_week" and p.tone == "watch"), None)
    arrived = max((p for p in h.paydays if 0 <= (today - p).days <= 2), default=None)
    if pay and arrived:
        where = f", mostly on {h.name(pay.category).lower()}" if pay.category else ""
        how = (f"{times(1 + pay.change_pct / 100)} as much" if pay.change_pct >= 100 else f"{pay.change_pct}% more")
        out.append(Nudge(f"nudge:payday:{arrived.isoformat()}", "payday", "heads_up",
                         f"Your salary came in. In past months you spent {how} a day in the week "
                         f"after payday{where}. Moving your savings first makes that week easier."))

    weekend = next((p for p in patterns if p.kind in ("weekend", "weekend_trend") and p.tone == "watch"), None)
    if weekend and today.weekday() in (4, 5):  # Friday or Saturday
        saturday = today + timedelta(days=5 - today.weekday())
        if weekend.kind == "weekend":
            how = (f"{times(1 + weekend.change_pct / 100)} as much as" if weekend.change_pct >= 100
                   else f"{weekend.change_pct}% more than")
            text = (f"Weekend ahead. A weekend day usually costs you {rs(weekend.figures['weekend_day'])}, "
                    f"{how} a weekday.")
        else:
            text = (f"Weekend ahead. Your weekends have cost {rs(weekend.figures['recent_per_weekend'])} lately, "
                    f"up from {rs(weekend.figures['before_per_weekend'])} before.")
        out.append(Nudge(f"nudge:weekend:{saturday.isoformat()}", "weekend", "heads_up", text))

    soon = sorted((b for b in bills if today <= b.due <= today + timedelta(days=3)), key=lambda b: b.due)
    if len(soon) >= 2:
        names = ", ".join(b.name for b in soon[:4])
        out.append(Nudge(f"nudge:bills:{today.isoformat()}", "bills", "heads_up",
                         f"{len(soon)} bills are due in the next three days, {rs(sum(b.amount for b in soon))} in all "
                         f"({names}). Keep that much in the account."))

    order = {"warning": 0, "heads_up": 1}
    return sorted(out, key=lambda n: order[n.level])
