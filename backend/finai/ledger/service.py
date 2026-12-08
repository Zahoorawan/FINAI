"""The ledger: every confirmed transaction of one user.

All writes go through `Ledger`, which resolves the account, categorises,
and applies the deduplication rule (business rule iii): the same payment
arriving by SMS and by statement is stored once.
"""

import hashlib
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import extract, func, select
from sqlalchemy.orm import Session

from finai.categorisation import LOW_CONFIDENCE, Categoriser, app_categoriser
from finai.ingestion.types import ParsedTxn
from finai.models import Account, Category, Transaction


class NotFound(LookupError):
    pass


@dataclass
class Prepared:
    """A parsed transaction placed in the ledger's terms, before it is saved."""

    txn: ParsedTxn
    account_id: uuid.UUID | None
    category_slug: str
    category_source: str
    merchant_id: uuid.UUID | None
    dedupe_key: str | None
    duplicate: bool
    category_confidence: float | None = None


def dedupe_keys(txns: list[ParsedTxn], account_ids: list[uuid.UUID | None]) -> list[str | None]:
    """Account + date + direction + amount, numbered by occurrence within one import.

    Two identical purchases on the same day stay two rows, while the same purchase
    seen again in another source maps onto the same key and is skipped.
    """
    seen: Counter[str] = Counter()
    keys: list[str | None] = []
    for txn, account_id in zip(txns, account_ids, strict=True):
        if account_id is None:
            keys.append(None)
            continue
        base = f"{account_id}|{txn.txn_date.isoformat()}|{txn.direction}|{txn.amount:.2f}"
        seen[base] += 1
        keys.append(hashlib.sha1(f"{base}|{seen[base]}".encode()).hexdigest())
    return keys


class Ledger:
    def __init__(self, session: Session, user_id: uuid.UUID, categoriser: Categoriser | None = None) -> None:
        self._session = session
        self._user_id = user_id
        self._categoriser = categoriser or app_categoriser(session)

    # ---- accounts -----------------------------------------------------------------

    def accounts(self) -> list[Account]:
        return list(
            self._session.scalars(select(Account).where(Account.user_id == self._user_id).order_by(Account.created_at))
        )

    def add_account(self, kind: str, institution: str, last4: str | None = None, nickname: str | None = None) -> Account:
        account = Account(user_id=self._user_id, kind=kind, institution=institution, last4=last4, nickname=nickname)
        self._session.add(account)
        self._session.flush()
        return account

    def resolve_account(self, txn: ParsedTxn, fallback: uuid.UUID | None) -> uuid.UUID | None:
        """Match by last four digits, then by institution, then the account the user picked."""
        accounts = self.accounts()
        if txn.account_hint:
            match = next((a for a in accounts if a.last4 == txn.account_hint), None)
            if match:
                return match.id
        if txn.institution:
            same_bank = [a for a in accounts if a.institution.lower() == txn.institution.lower()]
            if len(same_bank) == 1:
                return same_bank[0].id
        if fallback and any(a.id == fallback for a in accounts):
            return fallback
        return None

    def ensure_account_for(self, txn: ParsedTxn) -> uuid.UUID:
        wallets = {"JazzCash", "Easypaisa", "SadaPay", "NayaPay"}
        if txn.institution:
            kind = "wallet" if txn.institution in wallets else "bank"
            return self.add_account(kind, txn.institution, txn.account_hint).id
        if txn.channel == "card":
            return self.add_account("card", "Card", txn.account_hint).id
        return self.add_account("bank", "Bank account", txn.account_hint).id

    # ---- writes -------------------------------------------------------------------

    def prepare(self, txns: list[ParsedTxn], fallback_account: uuid.UUID | None) -> list[Prepared]:
        account_ids = [self.resolve_account(t, fallback_account) for t in txns]
        keys = dedupe_keys(txns, account_ids)
        existing = self._existing_keys([k for k in keys if k])
        prepared = []
        for txn, account_id, key in zip(txns, account_ids, keys, strict=True):
            cat = self._categoriser.categorise(self._user_id, txn.merchant_raw, txn.note, txn.direction, txn.channel)
            prepared.append(
                Prepared(txn, account_id, cat.category_slug, cat.source, cat.merchant_id, key, key in existing,
                         cat.confidence)
            )
        return prepared

    def save(
        self, items: list[Prepared], created_via: str, batch_id: uuid.UUID | None = None
    ) -> tuple[list[Transaction], int]:
        """Store prepared rows; returns the new transactions and how many were duplicates."""
        for item in items:
            if item.account_id is None:
                item.account_id = self.ensure_account_for(item.txn)
        if created_via == "manual":
            keys: list[str | None] = [f"manual:{uuid.uuid4()}" for _ in items]
        else:
            keys = dedupe_keys([i.txn for i in items], [i.account_id for i in items])
        existing = self._existing_keys([k for k in keys if k])
        created: list[Transaction] = []
        duplicates = 0
        for item, key in zip(items, keys, strict=True):
            if key in existing:
                duplicates += 1
                continue
            t = item.txn
            row = Transaction(
                user_id=self._user_id,
                account_id=item.account_id,
                batch_id=batch_id,
                txn_date=t.txn_date,
                txn_time=t.txn_time,
                amount=t.amount,
                direction=t.direction,
                channel=t.channel,
                merchant_raw=t.merchant_raw,
                note=t.note,
                merchant_id=item.merchant_id,
                category_id=self._categoriser.category_id(item.category_slug),
                category_source=item.category_source,
                category_confidence=item.category_confidence,
                balance_after=t.balance_after,
                reference=t.reference,
                dedupe_key=key,
                created_via=created_via,
            )
            self._session.add(row)
            created.append(row)
        self._session.flush()
        return created, duplicates

    def add_manual(self, txn: ParsedTxn, account_id: uuid.UUID, category_slug: str | None = None) -> Transaction:
        self._account(account_id)
        cat = self._categoriser.categorise(self._user_id, txn.merchant_raw, txn.note, txn.direction, txn.channel)
        if category_slug:
            if category_slug != cat.category_slug:
                self._categoriser.remember(self._user_id, txn.merchant_raw, category_slug)
            item = Prepared(txn, account_id, category_slug, "manual", cat.merchant_id, None, False, 1.0)
        else:
            item = Prepared(txn, account_id, cat.category_slug, cat.source, cat.merchant_id, None, False, cat.confidence)
        return self.save([item], "manual")[0][0]

    def remember_category(self, merchant_raw: str | None, category_slug: str) -> None:
        self._categoriser.remember(self._user_id, merchant_raw, category_slug)

    def update(self, txn_id: uuid.UUID, changes: dict) -> Transaction:
        row = self.get(txn_id)
        slug = changes.pop("category_slug", None)
        if slug:
            self._categoriser.category_id(slug)  # an unknown slug fails before anything changes
        if "account_id" in changes:
            self._account(changes["account_id"])
        renamed = "merchant_raw" in changes and changes["merchant_raw"] != row.merchant_raw
        for field_name, value in changes.items():
            setattr(row, field_name, value)
        if renamed:  # the shown name comes from the matched merchant, so match the new text again
            row.merchant_id = self._categoriser.categorise(
                self._user_id, row.merchant_raw, row.note, row.direction, row.channel).merchant_id
        if slug:
            row.category_id = self._categoriser.category_id(slug)
            row.category_source, row.category_confidence = "override", 1.0
            self._categoriser.remember(self._user_id, row.merchant_raw, slug)
        self._session.flush()
        return row

    def delete(self, txn_id: uuid.UUID) -> None:
        self._session.delete(self.get(txn_id))
        self._session.flush()

    # ---- reads --------------------------------------------------------------------

    def get(self, txn_id: uuid.UUID) -> Transaction:
        row = self._session.get(Transaction, txn_id)
        if row is None or row.user_id != self._user_id:
            raise NotFound("transaction")
        return row

    def find(
        self,
        start: date | None = None,
        end: date | None = None,
        category_slug: str | None = None,
        search: str | None = None,
        limit: int = 100,
        offset: int = 0,
        low_confidence: bool = False,
    ) -> list[Transaction]:
        query = select(Transaction).where(Transaction.user_id == self._user_id)
        if start:
            query = query.where(Transaction.txn_date >= start)
        if end:
            query = query.where(Transaction.txn_date <= end)
        if category_slug:
            query = query.join(Category).where(Category.slug == category_slug)
        if low_confidence:
            query = query.where(Transaction.category_confidence < LOW_CONFIDENCE)
        if search:
            query = query.where(Transaction.merchant_raw.ilike(f"%{search}%") | Transaction.note.ilike(f"%{search}%"))
        query = query.order_by(Transaction.txn_date.desc(), Transaction.txn_time.desc().nulls_last(), Transaction.created_at.desc())
        return list(self._session.scalars(query.limit(limit).offset(offset)).unique())

    def month_summary(self, year: int, month: int) -> dict:
        """Totals for one month and the month before, by category (FR-13)."""
        prev_year, prev_month = (year, month - 1) if month > 1 else (year - 1, 12)

        def by_category(y: int, m: int) -> dict[str, tuple[str, str, Decimal]]:
            rows = self._session.execute(
                select(Category.slug, Category.name, Category.kind, func.sum(Transaction.amount))
                .join(Category, Transaction.category_id == Category.id)
                .where(
                    Transaction.user_id == self._user_id,
                    extract("year", Transaction.txn_date) == y,
                    extract("month", Transaction.txn_date) == m,
                    Transaction.direction == "debit",
                )
                .group_by(Category.slug, Category.name, Category.kind)
            ).all()
            return {slug: (name, kind, total) for slug, name, kind, total in rows}

        def income(y: int, m: int) -> Decimal:
            return self._session.scalar(
                select(func.coalesce(func.sum(Transaction.amount), 0))
                .join(Category, Transaction.category_id == Category.id)
                .where(
                    Category.kind == "income",
                    Transaction.user_id == self._user_id,
                    extract("year", Transaction.txn_date) == y,
                    extract("month", Transaction.txn_date) == m,
                    Transaction.direction == "credit",
                )
            )

        current, previous = by_category(year, month), by_category(prev_year, prev_month)
        categories = sorted(
            (
                {
                    "slug": slug,
                    "name": name,
                    "spent": str(total),
                    "previous": str(previous.get(slug, (None, None, Decimal(0)))[2]),
                }
                for slug, (name, kind, total) in current.items()
                if kind == "expense"
            ),
            key=lambda c: Decimal(c["spent"]),
            reverse=True,
        )
        spent = sum((v[2] for v in current.values() if v[1] == "expense"), Decimal(0))
        prev_spent = sum((v[2] for v in previous.values() if v[1] == "expense"), Decimal(0))
        return {
            "year": year,
            "month": month,
            "spent": str(spent),
            "spent_previous": str(prev_spent),
            "income": str(income(year, month)),
            "cash_withdrawn": str(current.get("cash", (None, None, Decimal(0)))[2]),
            "categories": categories,
        }

    def daily_spend(self, start: date, end: date) -> dict[str, str]:
        """Expense total per day between two dates (inclusive), for charts."""
        rows = self._session.execute(
            select(Transaction.txn_date, func.sum(Transaction.amount))
            .join(Category, Transaction.category_id == Category.id)
            .where(
                Transaction.user_id == self._user_id,
                Transaction.direction == "debit",
                Category.kind == "expense",
                Transaction.txn_date >= start,
                Transaction.txn_date <= end,
            )
            .group_by(Transaction.txn_date)
        ).all()
        return {d.isoformat(): str(total) for d, total in rows}

    def daily_spend_by_category(self, start: date, end: date) -> dict[str, dict[date, float]]:
        """Expense per category per day between two dates (inclusive), for category forecasts."""
        rows = self._session.execute(
            select(Category.slug, Transaction.txn_date, func.sum(Transaction.amount))
            .join(Category, Transaction.category_id == Category.id)
            .where(
                Transaction.user_id == self._user_id,
                Transaction.direction == "debit",
                Category.kind == "expense",
                Transaction.txn_date >= start,
                Transaction.txn_date <= end,
            )
            .group_by(Category.slug, Transaction.txn_date)
        ).all()
        out: dict[str, dict[date, float]] = {}
        for slug, d, total in rows:
            out.setdefault(slug, {})[d] = float(total)
        return out

    def monthly_totals(self, months: int) -> list[dict]:
        """Spending and income for the last N months, oldest first."""
        month = func.date_trunc("month", Transaction.txn_date)
        rows = self._session.execute(
            select(month, Category.kind, func.sum(Transaction.amount))
            .join(Category, Transaction.category_id == Category.id)
            .where(Transaction.user_id == self._user_id, Category.kind.in_(("expense", "income")))
            .group_by(month, Category.kind)
        ).all()
        totals: dict[str, dict] = {}
        for m, kind, total in rows:
            key = m.date().isoformat()[:7]
            entry = totals.setdefault(key, {"month": key, "spent": Decimal(0), "income": Decimal(0)})
            entry["spent" if kind == "expense" else "income"] += total
        ordered = sorted(totals.values(), key=lambda e: e["month"])[-months:]
        return [{"month": e["month"], "spent": str(e["spent"]), "income": str(e["income"])} for e in ordered]

    # ---- helpers ------------------------------------------------------------------

    def _account(self, account_id: uuid.UUID) -> Account:
        account = self._session.get(Account, account_id)
        if account is None or account.user_id != self._user_id:
            raise NotFound("account")
        return account

    def _existing_keys(self, keys: list[str]) -> set[str]:
        if not keys:
            return set()
        return set(
            self._session.scalars(
                select(Transaction.dedupe_key).where(
                    Transaction.user_id == self._user_id, Transaction.dedupe_key.in_(keys)
                )
            )
        )
