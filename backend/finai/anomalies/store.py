"""Keeps each user's anomaly flags in `anomaly_flags`, refreshed from the ledger."""

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from finai.anomalies.detect import Item, find_anomalies
from finai.models import AnomalyFlag, Transaction
from finai.recurring.detect import series_key, tidy_label

HISTORY_DAYS = 400


class Alerts:
    def __init__(self, session: Session, user_id: uuid.UUID) -> None:
        self._session = session
        self._user_id = user_id

    def refresh(self, today: date | None = None) -> list[AnomalyFlag]:
        """Score the last year of debits; new flags open, dismissed ones stay dismissed."""
        today = today or date.today()
        rows = list(self._session.scalars(
            select(Transaction)
            .where(Transaction.user_id == self._user_id, Transaction.direction == "debit",
                   Transaction.txn_date >= today - timedelta(days=HISTORY_DAYS))
            .order_by(Transaction.txn_date, Transaction.txn_time.nulls_first(), Transaction.created_at)
        ).unique())
        items = [
            Item(t.id, t.txn_date, t.txn_time, float(t.amount),
                 series_key(t.merchant.canonical_name if t.merchant else None, t.merchant_raw or t.note),
                 t.merchant.canonical_name if t.merchant else tidy_label(t.merchant_raw or t.note or "this payment"),
                 t.category.slug, str(t.account_id))
            for t in rows
        ]
        flags = {f.ref: f for f in find_anomalies(items)}
        stored = {f.transaction_id: f for f in self._session.scalars(
            select(AnomalyFlag).where(AnomalyFlag.user_id == self._user_id)).unique()}
        for txn_id, flag in flags.items():
            row = stored.get(txn_id)
            if row is None:
                self._session.add(AnomalyFlag(user_id=self._user_id, transaction_id=txn_id, reason=flag.reason,
                                              detail=flag.detail, score=flag.score, status="open"))
            elif row.status == "open":
                row.reason, row.detail, row.score = flag.reason, flag.detail, flag.score
        for txn_id, row in stored.items():
            if txn_id not in flags and row.status == "open":
                self._session.delete(row)
        self._session.flush()
        return self.open()

    def open(self) -> list[AnomalyFlag]:
        return list(self._session.scalars(
            select(AnomalyFlag)
            .join(Transaction, AnomalyFlag.transaction_id == Transaction.id)
            .where(AnomalyFlag.user_id == self._user_id, AnomalyFlag.status == "open")
            .order_by(Transaction.txn_date.desc())
        ).unique())

    def dismiss(self, flag_id: uuid.UUID) -> AnomalyFlag:
        row = self._session.get(AnomalyFlag, flag_id)
        if row is None or row.user_id != self._user_id:
            raise LookupError("anomaly")
        row.status = "dismissed"
        self._session.flush()
        return row
