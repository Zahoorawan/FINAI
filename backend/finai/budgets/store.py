"""Keeps each user's budgets in `budgets` and reports their status from the ledger."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from finai.budgets.pace import HISTORY_DAYS, Assessment, assess, monthly_totals, suggest_limit
from finai.ledger import Ledger
from finai.models import Budget, Category


class BudgetError(ValueError):
    """A budget the user cannot have (not an expense category, or already set)."""


@dataclass(frozen=True)
class BudgetStatus:
    budget: Budget
    assessment: Assessment
    days_left: int  # after today

    @property
    def left_per_day(self) -> float:
        left = self.assessment.limit - self.assessment.spent
        return max(0.0, left) / max(1, self.days_left)


@dataclass(frozen=True)
class Suggestion:
    category_slug: str
    category_name: str
    monthly_limit: int
    last_months: list[float]  # most recent first
    already_set: bool


class Budgets:
    def __init__(self, session: Session, user_id: uuid.UUID) -> None:
        self._session = session
        self._user_id = user_id
        self._ledger = Ledger(session, user_id)

    def list(self) -> list[Budget]:
        rows = self._session.scalars(select(Budget).where(Budget.user_id == self._user_id)).unique()
        return sorted(rows, key=lambda b: (b.category is not None, -float(b.monthly_limit)))

    def set(self, category_slug: str | None, monthly_limit: Decimal) -> Budget:
        """Create the budget, or change its limit if the category already has one."""
        category = self._category(category_slug)
        existing = self._session.scalar(select(Budget).where(
            Budget.user_id == self._user_id,
            Budget.category_id == category.id if category else Budget.category_id.is_(None),
        ))
        if existing:
            existing.monthly_limit = monthly_limit
            self._session.flush()
            return existing
        row = Budget(user_id=self._user_id, category_id=category.id if category else None, monthly_limit=monthly_limit)
        self._session.add(row)
        self._session.flush()
        self._session.refresh(row)
        return row

    def update(self, budget_id: uuid.UUID, monthly_limit: Decimal) -> Budget:
        row = self._get(budget_id)
        row.monthly_limit = monthly_limit
        self._session.flush()
        return row

    def delete(self, budget_id: uuid.UUID) -> None:
        self._session.delete(self._get(budget_id))
        self._session.flush()

    def status(self, today: date | None = None) -> list[BudgetStatus]:
        today = today or date.today()
        budgets = self.list()
        if not budgets:
            return []
        start = today - timedelta(days=HISTORY_DAYS)
        by_category = self._ledger.daily_spend_by_category(start, today)
        total = {date.fromisoformat(d): float(v) for d, v in self._ledger.daily_spend(start, today).items()}
        end = (today.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        out = []
        for b in budgets:
            daily = total if b.category is None else by_category.get(b.category.slug, {})
            out.append(BudgetStatus(b, assess(daily, float(b.monthly_limit), today, overall=b.category is None),
                                    (end - today).days))
        return out

    def suggest(self, today: date | None = None) -> list[Suggestion]:
        """A limit per expense category from the median of the last three complete months."""
        today = today or date.today()
        first = today.replace(day=1)
        by_category = self._ledger.daily_spend_by_category(first - timedelta(days=100), first - timedelta(days=1))
        names = dict(self._session.execute(
            select(Category.slug, Category.name).where(Category.kind == "expense")).all())
        have = {b.category.slug for b in self.list() if b.category}
        out = []
        for slug, daily in by_category.items():
            if slug not in names:
                continue
            totals = monthly_totals(daily, first)
            limit = suggest_limit(totals)
            if limit:
                out.append(Suggestion(slug, names[slug], limit, [round(t, 2) for t in totals], slug in have))
        return sorted(out, key=lambda s: -s.monthly_limit)

    def _category(self, slug: str | None) -> Category | None:
        if slug is None:
            return None
        category = self._session.scalar(select(Category).where(Category.slug == slug))
        if category is None or category.kind != "expense":
            raise BudgetError("Budgets are for spending categories")
        return category

    def _get(self, budget_id: uuid.UUID) -> Budget:
        row = self._session.get(Budget, budget_id)
        if row is None or row.user_id != self._user_id:
            raise LookupError("budget")
        return row
