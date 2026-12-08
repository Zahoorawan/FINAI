"""Behaviour insights and proactive coaching.

One entry point, `coach(session, user_id, today)`, gives a per-user `Coach`:
- `patterns()`  behaviour insights ("you spend 40% more in the week after payday"), each with its numbers
- `weekly()`    a three-line summary of last week: what changed, one win, one thing to watch
- `nudges()`    messages for right now: a budget at risk, salary just arrived, a weekend ahead

The rules are pure functions in `patterns.py` and `coach.py`; this module only reads the user's ledger,
budgets, bills, goals and alerts for them. The web app, the assistant's tools and WhatsApp all use it,
so every channel says the same thing.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from finai.coaching.coach import BillLine, BudgetLine, GoalLine, Nudge, WeeklySummary, last_week, nudges, weekly_summary
from finai.coaching.patterns import FIXED, History, Insight, find_patterns
from finai.models import Category, Transaction

HISTORY_DAYS = 182  # about six months
MIN_DAYS_NOTE = "Patterns need about four weeks of transactions. Import more statements or SMS to see them."


class Coach:
    def __init__(self, session: Session, user_id: uuid.UUID, today: date | None = None) -> None:
        self._session = session
        self._user_id = user_id
        self.today = today or date.today()
        self._history: History | None = None
        self._patterns: list[Insight] | None = None
        self._budgets: list[BudgetLine] | None = None

    # -- data

    def history(self) -> History:
        """Everyday and fixed spending per category up to yesterday, and the days salary arrived."""
        if self._history is None:
            from finai.ledger import Ledger

            end = self.today - timedelta(days=1)
            daily = Ledger(self._session, self._user_id).daily_spend_by_category(end - timedelta(days=HISTORY_DAYS), end)
            first = min((d for days in daily.values() for d in days), default=self.today)
            names = {c.slug: c.name for c in self._session.scalars(select(Category))}
            self._history = History(daily, self._paydays(end - timedelta(days=HISTORY_DAYS)), first, end, names)
        return self._history

    def _paydays(self, start: date) -> list[date]:
        """The day the biggest income arrived in each month (salary first, other income if there is none)."""
        rows = self._session.execute(
            select(Transaction.txn_date, Transaction.amount, Category.slug)
            .join(Category, Transaction.category_id == Category.id)
            .where(Transaction.user_id == self._user_id, Transaction.direction == "credit",
                   Category.kind == "income", Transaction.txn_date >= start, Transaction.txn_date <= self.today)
        ).all()
        best: dict[tuple[int, int], tuple[bool, float, date]] = {}
        for d, amount, slug in rows:
            k = (d.year, d.month)
            cand = (slug == "salary", float(amount), d)
            if k not in best or cand[:2] > best[k][:2]:
                best[k] = cand
        return sorted(v[2] for v in best.values())

    def budget_lines(self) -> list[BudgetLine]:
        if self._budgets is None:
            from finai.budgets import budgets

            self._budgets = [BudgetLine(
                category=s.budget.category.name if s.budget.category else "All spending",
                slug=s.budget.category.slug if s.budget.category else None,
                state=s.assessment.state, limit=s.assessment.limit, spent=s.assessment.spent,
                projected=s.assessment.projected, left_per_day=s.left_per_day, days_left=s.days_left,
            ) for s in budgets(self._session, self._user_id).status(self.today)]
        return self._budgets

    def bill_lines(self) -> list[BillLine]:
        from finai.recurring import recurring_bills

        return [BillLine(s.merchant.canonical_name if s.merchant else s.label, float(s.expected_amount), s.next_due)
                for s in recurring_bills(self._session, self._user_id).list()
                if s.status != "dismissed" and s.direction == "debit"]

    def goal_lines(self) -> list[GoalLine]:
        from finai.goals import goals

        return [GoalLine(v.goal.name, v.projection.on_track) for v in goals(self._session, self._user_id).list(self.today)]

    def unusual_count(self, start: date, end: date) -> int:
        from finai.anomalies import alerts

        return sum(1 for f in alerts(self._session, self._user_id).open() if start <= f.transaction.txn_date <= end)

    # -- answers

    def patterns(self) -> list[Insight]:
        if self._patterns is None:
            self._patterns = find_patterns(self.history())
        return self._patterns

    def weekly(self) -> WeeklySummary | None:
        start, end = last_week(self.today)
        return weekly_summary(self.history(), self.today, self.patterns(), self.budget_lines(), self.bill_lines(),
                              self.goal_lines(), self.unusual_count(start, end))

    def nudges(self) -> list[Nudge]:
        return nudges(self.history(), self.today, self.patterns(), self.budget_lines(), self.bill_lines())


def coach(session: Session, user_id: uuid.UUID, today: date | None = None) -> Coach:
    return Coach(session, user_id, today)


__all__ = ["FIXED", "MIN_DAYS_NOTE", "BillLine", "BudgetLine", "Coach", "GoalLine", "History", "Insight", "Nudge", "WeeklySummary",
           "coach", "find_patterns", "last_week", "nudges", "weekly_summary"]
