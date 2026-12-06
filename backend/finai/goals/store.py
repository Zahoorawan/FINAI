"""Keeps each user's goals and contributions, and measures their real monthly surplus."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from finai.goals.plan import GoalInput, Projection, Scenario, ScenarioResult, project, share_surplus, what_if
from finai.ledger import Ledger
from finai.models import Category, Goal, GoalContribution, Transaction

SURPLUS_MONTHS = 3


class GoalError(ValueError):
    """A goal or contribution FinAI cannot accept, with a message for the user."""


@dataclass(frozen=True)
class Savings:
    monthly_surplus: float  # average income minus spending over the complete months used
    months_used: int
    category_spend: dict[str, float]  # average monthly spending per expense category
    category_names: dict[str, str]


@dataclass(frozen=True)
class GoalView:
    goal: Goal
    saved: float
    monthly_saving: float  # this goal's share of the surplus
    projection: Projection


class Goals:
    def __init__(self, session: Session, user_id: uuid.UUID) -> None:
        self._session = session
        self._user_id = user_id
        self._ledger = Ledger(session, user_id)

    # ---- goals ------------------------------------------------------------------------

    def create(self, name: str, target_amount: Decimal, target_date: date, starting_amount: Decimal = Decimal(0)) -> Goal:
        row = Goal(user_id=self._user_id, name=name.strip(), target_amount=target_amount, target_date=target_date,
                   starting_amount=starting_amount)
        self._session.add(row)
        self._session.flush()
        return row

    def update(self, goal_id: uuid.UUID, changes: dict) -> Goal:
        row = self.get(goal_id)
        for key in ("name", "target_amount", "target_date", "starting_amount"):
            if changes.get(key) is not None:
                setattr(row, key, changes[key].strip() if key == "name" else changes[key])
        self._session.flush()
        return row

    def delete(self, goal_id: uuid.UUID) -> None:
        self._session.delete(self.get(goal_id))
        self._session.flush()

    def get(self, goal_id: uuid.UUID) -> Goal:
        row = self._session.get(Goal, goal_id)
        if row is None or row.user_id != self._user_id:
            raise LookupError("goal")
        return row

    def contribute(self, goal_id: uuid.UUID, amount: Decimal | None, on: date | None, note: str | None = None,
                   transaction_id: uuid.UUID | None = None) -> GoalContribution:
        """Record money put towards a goal. With `transaction_id`, a transfer out of the ledger
        (to a savings account or wallet) counts, for its own amount unless one is given."""
        goal = self.get(goal_id)
        if transaction_id is not None:
            txn = self._session.get(Transaction, transaction_id)
            if txn is None or txn.user_id != self._user_id:
                raise LookupError("transaction")
            if txn.direction != "debit":
                raise GoalError("Only money going out can be put towards a goal")
            if self._session.scalar(select(GoalContribution).where(GoalContribution.transaction_id == transaction_id)):
                raise GoalError("That transfer is already counted towards a goal")
            amount = amount or txn.amount
            on = on or txn.txn_date
        if amount is None or amount <= 0:
            raise GoalError("Enter an amount above zero")
        row = GoalContribution(goal_id=goal.id, amount=amount, contributed_on=on or date.today(), note=note,
                               transaction_id=transaction_id)
        self._session.add(row)
        self._session.flush()
        self._session.refresh(goal)
        return row

    # ---- progress -----------------------------------------------------------------------

    def savings(self, today: date | None = None) -> Savings:
        """Average monthly surplus and category spending over the last complete months.

        Income and spending exclude transfers between the user's own accounts and cash
        withdrawals, so moving money to a savings account is not counted as spending."""
        today = today or date.today()
        current = today.strftime("%Y-%m")
        months = [m for m in self._ledger.monthly_totals(SURPLUS_MONTHS + 1) if m["month"] < current][-SURPLUS_MONTHS:]
        surplus = sum(float(m["income"]) - float(m["spent"]) for m in months) / len(months) if months else 0.0
        first = today.replace(day=1)
        start = (first - timedelta(days=1)).replace(day=1)
        for _ in range(max(0, len(months) - 1)):
            start = (start - timedelta(days=1)).replace(day=1)
        spend = self._ledger.daily_spend_by_category(start, first - timedelta(days=1)) if months else {}
        names = dict(self._session.execute(select(Category.slug, Category.name).where(Category.kind == "expense")).all())
        per_month = {slug: round(sum(days.values()) / len(months), 2) for slug, days in spend.items() if slug in names}
        return Savings(round(surplus, 2), len(months), per_month, names)

    def list(self, today: date | None = None) -> list[GoalView]:
        today = today or date.today()
        rows = list(self._session.scalars(
            select(Goal).where(Goal.user_id == self._user_id).order_by(Goal.target_date, Goal.created_at)))
        if not rows:
            return []
        saved = [self._saved(g) for g in rows]
        shares = share_surplus(self.savings(today).monthly_surplus,
                               [max(0.0, float(g.target_amount) - s) for g, s in zip(rows, saved, strict=True)])
        return [
            GoalView(g, s, share, project(GoalInput(float(g.target_amount), s, g.target_date, share), today))
            for g, s, share in zip(rows, saved, shares, strict=True)
        ]

    def view(self, goal_id: uuid.UUID, today: date | None = None) -> GoalView:
        for v in self.list(today):
            if v.goal.id == goal_id:
                return v
        raise LookupError("goal")

    def what_if(self, goal_id: uuid.UUID, scenarios: list[Scenario], today: date | None = None
                ) -> tuple[GoalView, list[ScenarioResult]]:
        today = today or date.today()
        v = self.view(goal_id, today)
        savings = self.savings(today)
        named = [s if s.label else Scenario(_label(s, savings.category_names), s.cuts, s.extra) for s in scenarios]
        goal = GoalInput(float(v.goal.target_amount), v.saved, v.goal.target_date, v.monthly_saving)
        return v, what_if(goal, named, savings.category_spend, today)

    @staticmethod
    def _saved(goal: Goal) -> float:
        return float(goal.starting_amount) + sum(float(c.amount) for c in goal.contributions)


def _label(s: Scenario, names: dict[str, str]) -> str:
    parts = [f"spend Rs {amount:,.0f} less on {names.get(slug, slug).lower()}" for slug, amount in s.cuts.items() if amount > 0]
    if s.extra > 0:
        parts.append(f"save Rs {s.extra:,.0f} more")
    text = " and ".join(parts) or "as now"
    return text[0].upper() + text[1:]
