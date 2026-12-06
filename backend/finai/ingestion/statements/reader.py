"""Bank statement reading for CSV and PDF files (report section 4.4.1, FR-04, FR-05).

`read_statement` turns a file into rows in the common schema and checks them
by balance reconciliation: opening balance plus credits minus debits must give
each row's balance. Rows that break the chain are flagged for the user.
"""

import csv
import io
import re
from dataclasses import dataclass, field
from decimal import Decimal

from finai.ingestion.channels import guess_channel
from finai.ingestion.text_fields import parse_date, parse_money
from finai.ingestion.types import ParsedTxn

_SYNONYMS = {
    "date": ["transaction date", "txn date", "trans date", "posting date", "post date", "value date", "date"],
    "description": ["description", "narration", "particulars", "details", "transaction details", "remarks", "memo"],
    "debit": ["debit", "withdrawal", "withdrawals", "dr", "money out", "paid out", "debit amount"],
    "credit": ["credit", "deposit", "deposits", "cr", "money in", "paid in", "credit amount"],
    "amount": ["amount", "transaction amount", "amount (pkr)", "amount pkr"],
    "balance": ["balance", "running balance", "closing balance", "available balance", "balance (pkr)"],
    "reference": ["reference", "ref", "ref no", "cheque no", "chq no", "instrument no", "transaction id"],
}


class StatementError(ValueError):
    """The file could not be read as a statement."""


@dataclass
class Reconciliation:
    checked: bool
    opening_balance: Decimal | None = None
    closing_balance: Decimal | None = None
    total_debits: Decimal = Decimal(0)
    total_credits: Decimal = Decimal(0)
    mismatched_rows: list[int] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.checked and not self.mismatched_rows

    def to_json(self) -> dict:
        def s(v: Decimal | None) -> str | None:
            return str(v) if v is not None else None

        return {
            "checked": self.checked,
            "ok": self.ok,
            "opening_balance": s(self.opening_balance),
            "closing_balance": s(self.closing_balance),
            "total_debits": str(self.total_debits),
            "total_credits": str(self.total_credits),
            "mismatched_rows": self.mismatched_rows,
        }


@dataclass
class StatementResult:
    rows: list[ParsedTxn]
    reconciliation: Reconciliation
    warnings: list[str]


def read_statement(filename: str, data: bytes) -> StatementResult:
    name = filename.lower()
    if name.endswith(".csv"):
        table = _csv_table(data)
        parser = "statement.csv"
    elif name.endswith(".pdf"):
        table = _pdf_table(data)
        parser = "statement.pdf"
    else:
        raise StatementError("Upload a PDF or CSV statement")

    header_index, columns = _find_header(table)
    rows = _rows(table[header_index + 1 :], columns, parser)
    if not rows:
        raise StatementError("No transactions found in this statement")
    reconciliation = reconcile(rows)
    warnings = []
    if reconciliation.mismatched_rows:
        warnings.append(f"{len(reconciliation.mismatched_rows)} rows do not match the running balance")
    for i in reconciliation.mismatched_rows:
        rows[i].issues.append("balance does not match previous row plus this amount")
    return StatementResult(rows, reconciliation, warnings)


def reconcile(rows: list[ParsedTxn]) -> Reconciliation:
    debits = sum((r.amount for r in rows if r.direction == "debit"), Decimal(0))
    credits = sum((r.amount for r in rows if r.direction == "credit"), Decimal(0))
    balances = [r.balance_after for r in rows]
    if not rows or any(b is None for b in balances):
        return Reconciliation(False, total_debits=debits, total_credits=credits)

    def signed(r: ParsedTxn) -> Decimal:
        return r.amount if r.direction == "credit" else -r.amount

    opening = balances[0] - signed(rows[0])
    mismatched = [
        i for i in range(1, len(rows)) if balances[i - 1] + signed(rows[i]) != balances[i]
    ]
    return Reconciliation(True, opening, balances[-1], debits, credits, mismatched)


def _csv_table(data: bytes) -> list[list[str]]:
    text = data.decode("utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO(text), dialect) if any(c.strip() for c in row)]


def _pdf_table(data: bytes) -> list[list[str]]:
    import pdfplumber

    try:
        pdf = pdfplumber.open(io.BytesIO(data))
    except Exception as exc:  # pdfminer raises many types for broken files
        raise StatementError("This PDF could not be opened") from exc
    table: list[list[str]] = []
    with pdf:
        text_chars = 0
        for page in pdf.pages:
            text_chars += len(page.chars)
            for found in page.extract_tables():
                for row in found:
                    cells = [" ".join((c or "").split()) for c in row]
                    if any(cells):
                        table.append(cells)
        if not table and text_chars:
            table = _text_lines_table(pdf)
    if not table:
        raise StatementError("This PDF has no readable text. Scanned statements need OCR, which is not set up yet")
    return table


_LINE = re.compile(
    r"^(?P<date>\d{1,2}[-/ ][A-Za-z0-9]{2,3}[-/ ]\d{2,4})\s+(?P<desc>.+?)\s+"
    r"(?P<amount>[\d,]+\.\d{2})(?:\s*(?P<drcr>Dr|Cr))?\s+(?P<balance>-?[\d,]+\.\d{2})(?:\s*(?:Dr|Cr))?$",
    re.I,
)


def _text_lines_table(pdf) -> list[list[str]]:
    """Fallback for PDFs drawn without table lines: date, description, amount, balance."""
    table = [["date", "description", "amount", "balance"]]
    previous_balance: Decimal | None = None
    for page in pdf.pages:
        for line in (page.extract_text() or "").splitlines():
            match = _LINE.match(line.strip())
            if not match:
                continue
            amount = parse_money(match["amount"]) or Decimal(0)
            balance = parse_money(match["balance"])
            if match["drcr"]:
                sign = -1 if match["drcr"].lower() == "dr" else 1
            elif previous_balance is not None and balance is not None:
                sign = 1 if balance >= previous_balance else -1
            else:
                sign = -1
            previous_balance = balance
            table.append([match["date"], match["desc"], str(sign * amount), match["balance"]])
    return table if len(table) > 1 else []


def _find_header(table: list[list[str]]) -> tuple[int, dict[str, int]]:
    for index, row in enumerate(table[:40]):
        columns = _map_columns(row)
        if "date" in columns and ("amount" in columns or "debit" in columns or "credit" in columns):
            return index, columns
    raise StatementError("Could not find the date and amount columns in this statement")


def _map_columns(row: list[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    cells = [re.sub(r"\s+", " ", c.lower()).strip(" .:") for c in row]
    for field_name, names in _SYNONYMS.items():
        for name in names:
            if name in cells and cells.index(name) not in found.values():
                found[field_name] = cells.index(name)
                break
    return found


def _cell(row: list[str], columns: dict[str, int], key: str) -> str:
    index = columns.get(key)
    return row[index] if index is not None and index < len(row) else ""


def _rows(body: list[list[str]], columns: dict[str, int], parser: str) -> list[ParsedTxn]:
    rows: list[ParsedTxn] = []
    for raw in body:
        txn_date = parse_date(_cell(raw, columns, "date"))
        description = _cell(raw, columns, "description")
        if txn_date is None:
            # A wrapped description continues the row above it.
            if rows and description and not _looks_like_total(description):
                rows[-1].merchant_raw = f"{rows[-1].merchant_raw or ''} {description}".strip()
            continue
        if _looks_like_total(description):
            continue
        amount, direction = _amount(raw, columns)
        if amount is None:
            continue
        rows.append(
            ParsedTxn(
                txn_date=txn_date,
                amount=amount,
                direction=direction,
                channel=guess_channel(description),
                merchant_raw=description or None,
                reference=_cell(raw, columns, "reference") or None,
                balance_after=parse_money(_cell(raw, columns, "balance")),
                parser=parser,
            )
        )
    return rows


def _amount(row: list[str], columns: dict[str, int]) -> tuple[Decimal | None, str]:
    debit = parse_money(_cell(row, columns, "debit"))
    credit = parse_money(_cell(row, columns, "credit"))
    if debit:
        return abs(debit), "debit"
    if credit:
        return abs(credit), "credit"
    amount = parse_money(_cell(row, columns, "amount"))
    if not amount:
        return None, "debit"
    return abs(amount), "credit" if amount > 0 else "debit"


def _looks_like_total(text: str) -> bool:
    return bool(re.match(r"^(?:opening|closing|total|balance b/f|balance c/f|brought forward|carried forward)", text, re.I))


__all__ = ["Reconciliation", "StatementError", "StatementResult", "read_statement", "reconcile"]
