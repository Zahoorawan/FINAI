"""Render a ledger as the files a bank would give a customer."""

import csv
import io
from decimal import Decimal

from pakledger.ledger import LedgerRow


def _fmt(value: Decimal) -> str:
    return f"{value:,.2f}"


def to_csv(rows: list[LedgerRow], layout: str = "split") -> bytes:
    """layout 'split' has Debit and Credit columns; 'signed' has one signed Amount column."""
    out = io.StringIO()
    writer = csv.writer(out)
    if layout == "split":
        writer.writerow(["Transaction Date", "Description", "Debit", "Credit", "Balance"])
        for r in rows:
            debit = _fmt(r.amount) if r.direction == "debit" else ""
            credit = _fmt(r.amount) if r.direction == "credit" else ""
            writer.writerow([r.txn_date.strftime("%d/%m/%Y"), r.description, debit, credit, _fmt(r.balance_after)])
    else:
        writer.writerow(["Date", "Narration", "Amount", "Balance"])
        for r in rows:
            sign = "-" if r.direction == "debit" else ""
            writer.writerow([r.txn_date.isoformat(), r.description, f"{sign}{r.amount:.2f}", f"{r.balance_after:.2f}"])
    return out.getvalue().encode()


def to_pdf(rows: list[LedgerRow], layout: str = "grid", bank: str = "Example Bank Limited") -> bytes:
    """layout 'grid' draws a ruled table; 'plain' prints aligned text lines with Dr/Cr markers."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()
    story = [Paragraph(bank, styles["Title"]), Paragraph("Account statement", styles["Normal"]), Spacer(1, 12)]
    if layout == "grid":
        data = [["Date", "Particulars", "Withdrawal", "Deposit", "Balance"]]
        for r in rows:
            data.append([
                r.txn_date.strftime("%d-%b-%Y"),
                r.description,
                _fmt(r.amount) if r.direction == "debit" else "",
                _fmt(r.amount) if r.direction == "credit" else "",
                _fmt(r.balance_after),
            ])
        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8)]))
        story.append(table)
    else:
        for r in rows:
            marker = "Dr" if r.direction == "debit" else "Cr"
            line = f"{r.txn_date.strftime('%d-%m-%Y')} {r.description} {_fmt(r.amount)} {marker} {_fmt(r.balance_after)}"
            story.append(Paragraph(line, styles["Code"]))
    doc.build(story)
    return buffer.getvalue()
