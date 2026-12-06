"""Starter questions for the Assistant page, picked from what is in the user's data."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy.orm import Session

from finai.budgets import budgets
from finai.goals import goals
from finai.ledger import Ledger
from finai.recurring import recurring_bills


def starters(session: Session, user_id: uuid.UUID, today: date | None = None, count: int = 4) -> list[str]:
    today = today or date.today()
    out: list[str] = []
    ledger = Ledger(session, user_id)
    summary = ledger.month_summary(today.year, today.month)
    last = (today.replace(day=1) - timedelta(days=1))
    if summary["categories"]:
        top = summary["categories"][0]["name"].lower()
        out.append(f"How much have I spent on {top} this month?")
    elif ledger.month_summary(last.year, last.month)["categories"]:
        out.append(f"Where did my money go in {last:%B}?")

    statuses = budgets(session, user_id).status(today)
    risky = [s for s in statuses if s.assessment.state in ("likely_over", "over")]
    if risky:
        worst = max(risky, key=lambda s: s.assessment.projected / max(1.0, s.assessment.limit))
        name = worst.budget.category.name if worst.budget.category else "overall"
        out.append(f"Why is my {name} budget at risk?")
    elif statuses:
        out.append("How are my budgets doing?")

    views = goals(session, user_id).list(today)
    if views:
        out.append(f"How can I reach {views[0].goal.name} sooner?")

    bills = [b for b in recurring_bills(session, user_id).list() if b.direction == "debit" and b.status != "dismissed"]
    if bills:
        out.append("Which bills are due this week?")

    if summary["categories"]:
        out.append("Where is my spending heading this month?")
    out.append("Log Rs 500 for chai and samosay, paid cash")
    seen, unique = set(), []
    for q in out:
        if q not in seen:
            seen.add(q)
            unique.append(q)
    return unique[:count]
