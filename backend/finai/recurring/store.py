"""Keeps each user's recurring series in `recurring_series`, refreshed from the ledger."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from finai.models import RecurringSeries, Transaction
from finai.recurring.detect import NOT_BILLS, Payment, detect, series_key, tidy_label

HISTORY_DAYS = 800
STATUSES = ("suggested", "confirmed", "dismissed")


class RecurringBills:
    def __init__(self, session: Session, user_id: uuid.UUID) -> None:
        self._session = session
        self._user_id = user_id

    def refresh(self, today: date | None = None) -> list[RecurringSeries]:
        """Detect series in the ledger and store them; a user's confirm or dismiss is kept."""
        today = today or date.today()
        rows = self._session.scalars(
            select(Transaction).where(
                Transaction.user_id == self._user_id,
                Transaction.txn_date >= today - timedelta(days=HISTORY_DAYS),
                Transaction.txn_date <= today,
            )
        ).unique()
        payments = []
        by_ref: dict[uuid.UUID, Transaction] = {}
        for t in rows:
            if t.created_via == "manual" and t.channel == "cash" and not t.merchant_id:
                key = series_key(None, t.merchant_raw or t.note)
            else:
                key = series_key(t.merchant.canonical_name if t.merchant else None, t.merchant_raw)
            payments.append(Payment(t.txn_date, float(t.amount), key, t.merchant.canonical_name if t.merchant else
                                    (t.merchant_raw or t.note or "Payment"), t.direction, t.category.slug, t.channel, t.id))
            by_ref[t.id] = t

        stored = {(s.key, s.direction, s.interval): s for s in self._session.scalars(
            select(RecurringSeries).where(RecurringSeries.user_id == self._user_id))}
        seen = set()
        for s in detect(payments, today):
            if s.category in NOT_BILLS:
                continue
            last = by_ref[s.last.ref]
            change = s.recent_price_change
            ident = (s.key, s.direction, s.interval)
            seen.add(ident)
            row = stored.get(ident)
            if row is None:
                row = RecurringSeries(user_id=self._user_id, key=s.key, direction=s.direction, interval=s.interval,
                                      status="suggested")
                self._session.add(row)
            row.label = s.label if last.merchant_id else tidy_label(s.label)
            row.merchant_id = last.merchant_id
            row.category_id = last.category_id
            row.expected_amount = Decimal(str(s.expected_amount))
            row.amount_varies = s.amount_varies
            row.last_date = s.last.day
            row.last_amount = last.amount
            row.next_due = s.next_due
            row.previous_amount = Decimal(str(change.old)) if change else None
            row.price_changed_on = change.day if change else None
            row.occurrences = len(s.payments)
            row.active = True
        for ident, row in stored.items():
            if ident not in seen:
                row.active = False
        self._session.flush()
        return self.list()

    def list(self) -> list[RecurringSeries]:
        return list(self._session.scalars(
            select(RecurringSeries)
            .where(RecurringSeries.user_id == self._user_id, RecurringSeries.active.is_(True))
            .order_by(RecurringSeries.next_due)
        ).unique())

    def set_status(self, series_id: uuid.UUID, status: str) -> RecurringSeries:
        if status not in STATUSES:
            raise ValueError(status)
        row = self._session.get(RecurringSeries, series_id)
        if row is None or row.user_id != self._user_id:
            raise LookupError("recurring series")
        row.status = status
        self._session.flush()
        return row
