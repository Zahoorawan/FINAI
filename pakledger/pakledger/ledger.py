from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class LedgerRow:
    """One ground-truth transaction."""

    txn_date: date
    description: str
    amount: Decimal
    direction: str  # debit or credit
    balance_after: Decimal
    category: str = "other"
    reference: str | None = None
    is_recurring: bool = False
    is_anomaly: bool = False


def running_rows(opening: Decimal, entries: list[tuple[date, str, str, str]]) -> list[LedgerRow]:
    """Build rows with a consistent running balance from (date, description, amount, direction)."""
    balance = opening
    rows = []
    for txn_date, description, amount, direction in entries:
        value = Decimal(amount)
        balance = balance + value if direction == "credit" else balance - value
        rows.append(LedgerRow(txn_date, description, value, direction, balance))
    return rows
