from datetime import date
from decimal import Decimal

import pytest
from pakledger.ledger import running_rows
from pakledger.render import to_csv, to_pdf

from finai.ingestion.statements import StatementError, read_statement

ENTRIES = [
    (date(2026, 11, 1), "SALARY CREDIT ABC PVT LTD", "85000.00", "credit"),
    (date(2026, 11, 2), "POS PURCHASE IMTIAZ SUPER MARKET KHI 004512", "6450.50", "debit"),
    (date(2026, 11, 3), "RAAST P2P TO ALI RAZA", "12000.00", "debit"),
    (date(2026, 11, 5), "K-ELECTRIC BILL PAYMENT", "7340.00", "debit"),
    (date(2026, 11, 9), "ATM CASH WITHDRAWAL F-10 ISB", "10000.00", "debit"),
    (date(2026, 11, 12), "NETFLIX.COM ECOM", "1450.00", "debit"),
]
ROWS = running_rows(Decimal("15000.00"), ENTRIES)


def _check(result) -> None:
    assert len(result.rows) == len(ENTRIES)
    assert [r.amount for r in result.rows] == [Decimal(e[2]) for e in ENTRIES]
    assert [r.direction for r in result.rows] == [e[3] for e in ENTRIES]
    assert [r.txn_date for r in result.rows] == [e[0] for e in ENTRIES]
    assert result.reconciliation.ok
    assert result.reconciliation.opening_balance == Decimal("15000.00")
    assert result.reconciliation.closing_balance == ROWS[-1].balance_after


@pytest.mark.parametrize("layout", ["split", "signed"])
def test_csv_layouts(layout: str) -> None:
    _check(read_statement("statement.csv", to_csv(ROWS, layout)))


@pytest.mark.parametrize("layout", ["grid", "plain"])
def test_pdf_layouts(layout: str) -> None:
    result = read_statement("statement.pdf", to_pdf(ROWS, layout))
    _check(result)
    assert result.rows[2].channel == "raast"
    assert result.rows[4].channel == "atm"


def test_broken_balance_chain_is_flagged() -> None:
    data = to_csv(ROWS, "split").decode().replace("6,450.50", "6,405.50", 1).encode()
    result = read_statement("s.csv", data)
    assert not result.reconciliation.ok
    assert result.reconciliation.mismatched_rows == [1]
    assert result.rows[1].issues


def test_rejects_unknown_file_type() -> None:
    with pytest.raises(StatementError):
        read_statement("statement.xlsx", b"")
