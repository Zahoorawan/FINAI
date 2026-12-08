"""Money personality: which spending type a user is closest to, and why.

The type comes from k-means clusters learned on synthetic PakLedger users (`train.py`); the app
only matches a user's habit numbers to the nearest cluster centre (`model.py`), on this server,
without any outside AI service. (When the user asks the assistant, the result is phrased by Gemini
like any tool result; no transactions are sent for it.)
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from finai.personality.features import FEATURES, MIN_DAYS, Habits, habits
from finai.personality.model import KINDS, LABELS, Kind, Match, Model, Reason, load

NOT_ENOUGH = "Your money personality needs about two months of transactions. Import more statements or SMS to see it."
NO_MODEL = "The money-personality model is not trained on this server. Run: python -m finai.cli train-personality"


@dataclass(frozen=True)
class Personality:
    match: Match | None
    habits: Habits | None
    note: str | None  # why there is no match, when there is none


def income_by_month(session: Session, user_id: uuid.UUID, start: date, end: date) -> dict[tuple[int, int], float]:
    from finai.models import Category, Transaction

    month = func.date_trunc("month", Transaction.txn_date)
    rows = session.execute(
        select(month, func.sum(Transaction.amount))
        .join(Category, Transaction.category_id == Category.id)
        .where(Transaction.user_id == user_id, Transaction.direction == "credit", Category.kind == "income",
               Transaction.txn_date >= start, Transaction.txn_date <= end)
        .group_by(month)
    ).all()
    return {(m.year, m.month): float(total) for m, total in rows}


def everyday_purchases(session: Session, user_id: uuid.UUID, start: date, end: date) -> list[tuple[date, float]]:
    """Date and amount of single everyday purchases (expense categories outside the fixed ones)."""
    from finai.coaching.patterns import FIXED
    from finai.models import Category, Transaction

    rows = session.execute(
        select(Transaction.txn_date, Transaction.amount)
        .join(Category, Transaction.category_id == Category.id)
        .where(Transaction.user_id == user_id, Transaction.direction == "debit", Category.kind == "expense",
               Category.slug.not_in(FIXED), Transaction.txn_date >= start, Transaction.txn_date <= end)
    ).all()
    return [(d, float(a)) for d, a in rows]


def personality(session: Session, user_id: uuid.UUID, today: date | None = None) -> Personality:
    from finai.coaching import coach

    model = load()
    if model is None:
        return Personality(None, None, NO_MODEL)
    h = coach(session, user_id, today).history()
    found = habits(h, income_by_month(session, user_id, h.start, h.end), everyday_purchases(session, user_id, h.start, h.end))
    if found is None:
        return Personality(None, None, NOT_ENOUGH)
    return Personality(model.match(found), found, None)


__all__ = ["FEATURES", "KINDS", "LABELS", "MIN_DAYS", "NOT_ENOUGH", "Habits", "Kind", "Match", "Model", "Personality",
           "Reason", "habits", "load", "personality"]
