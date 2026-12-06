"""Imports: turn pasted SMS or an uploaded statement into a preview the user
confirms (FR-11), then commit the confirmed rows to the ledger."""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from finai.ingestion.sms import Extractor, read_sms, split_messages
from finai.ingestion.statements import read_statement
from finai.ingestion.types import ParsedTxn
from finai.ledger import Ledger, NotFound, Prepared
from finai.models import ImportBatch, RawMessage


class ImportClosed(ValueError):
    pass


@dataclass
class RowEdit:
    index: int
    include: bool = True
    category_slug: str | None = None
    account_id: uuid.UUID | None = None


class Imports:
    def __init__(self, session: Session, ledger: Ledger, user_id: uuid.UUID, fallback: Extractor | None = None) -> None:
        self._session = session
        self._ledger = ledger
        self._user_id = user_id
        self._fallback = fallback

    def preview_sms(self, text: str, received_on: date, account_id: uuid.UUID | None = None) -> ImportBatch:
        batch = ImportBatch(user_id=self._user_id, source="sms", account_id=account_id)
        self._session.add(batch)
        self._session.flush()

        txns: list[ParsedTxn] = []
        skipped: list[dict] = []
        for message in split_messages(text):
            result = read_sms(message, received_on, self._fallback)
            self._session.add(
                RawMessage(
                    user_id=self._user_id,
                    batch_id=batch.id,
                    text=message,
                    kind=result.kind,
                    parser=result.txn.parser if result.txn else None,
                )
            )
            if result.txn:
                txns.append(result.txn)
            else:
                skipped.append({"text": message, "kind": result.kind})

        batch.rows = self._rows(self._ledger.prepare(txns, account_id))
        batch.summary = {"messages": len(txns) + len(skipped), "skipped": skipped}
        self._session.flush()
        return batch

    def preview_statement(self, filename: str, data: bytes, account_id: uuid.UUID | None) -> ImportBatch:
        result = read_statement(filename, data)
        source = "pdf" if filename.lower().endswith(".pdf") else "csv"
        batch = ImportBatch(user_id=self._user_id, source=source, account_id=account_id, filename=filename)
        self._session.add(batch)
        self._session.flush()
        batch.rows = self._rows(self._ledger.prepare(result.rows, account_id))
        batch.summary = {"reconciliation": result.reconciliation.to_json(), "warnings": result.warnings}
        self._session.flush()
        return batch

    def get(self, batch_id: uuid.UUID) -> ImportBatch:
        batch = self._session.get(ImportBatch, batch_id)
        if batch is None or batch.user_id != self._user_id:
            raise NotFound("import")
        return batch

    def commit(self, batch_id: uuid.UUID, edits: list[RowEdit]) -> tuple[int, int]:
        batch = self.get(batch_id)
        if batch.status != "preview":
            raise ImportClosed("This import was already handled")
        by_index = {e.index: e for e in edits}
        items: list[Prepared] = []
        for index, row in enumerate(batch.rows):
            edit = by_index.get(index, RowEdit(index, include=not row["duplicate"]))
            if not edit.include:
                continue
            txn = ParsedTxn.from_json(row["txn"])
            slug = edit.category_slug or row["category_slug"]
            source, confidence = row["category_source"], row.get("category_confidence")
            if edit.category_slug and edit.category_slug != row["category_slug"]:
                self._ledger.remember_category(txn.merchant_raw, edit.category_slug)
                source, confidence = "override", 1.0
            account = edit.account_id or (uuid.UUID(row["account_id"]) if row["account_id"] else batch.account_id)
            merchant = uuid.UUID(row["merchant_id"]) if row.get("merchant_id") else None
            items.append(Prepared(txn, account, slug, source, merchant, None, False, confidence))
        created, duplicates = self._ledger.save(items, batch.source, batch.id)
        batch.status = "committed"
        batch.summary = {**batch.summary, "created": len(created), "duplicates": duplicates}
        self._session.flush()
        return len(created), duplicates

    def discard(self, batch_id: uuid.UUID) -> None:
        batch = self.get(batch_id)
        if batch.status == "preview":
            batch.status = "discarded"
            batch.rows = []
            self._session.flush()

    @staticmethod
    def _rows(prepared: list[Prepared]) -> list[dict]:
        return [
            {
                "txn": p.txn.to_json(),
                "account_id": str(p.account_id) if p.account_id else None,
                "category_slug": p.category_slug,
                "category_source": p.category_source,
                "category_confidence": p.category_confidence,
                "merchant_id": str(p.merchant_id) if p.merchant_id else None,
                "duplicate": p.duplicate,
            }
            for p in prepared
        ]
