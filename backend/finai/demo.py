"""Development-only demo account filled with PakLedger synthetic data.

    python -m finai.cli seed-demo

Creates (or recreates) test@gmail.com / 12345678 with about six months of a
synthetic Islamabad salaried persona's transactions. Never run in production.
"""

from datetime import date

from pakledger.generator import DEFAULT_PERSONA, Generator
from sqlalchemy import select
from sqlalchemy.orm import Session

from finai.anomalies import alerts
from finai.auth.service import register
from finai.categorisation import app_categoriser
from finai.ingestion.types import ParsedTxn
from finai.ledger import Ledger, Prepared
from finai.models import User
from finai.recurring import recurring_bills

DEMO_EMAIL = "test@gmail.com"
DEMO_PASSWORD = "12345678"


def _months_back(today: date, months: int) -> date:
    year, month = today.year, today.month - months
    while month < 1:
        month += 12
        year -= 1
    return date(year, month, 1)


def seed_demo(session: Session, today: date | None = None, months: int = 6, seed: int = 7) -> int:
    today = today or date.today()
    existing = session.scalar(select(User).where(User.email == DEMO_EMAIL))
    if existing:
        session.delete(existing)
        session.flush()

    user = register(session, DEMO_EMAIL, DEMO_PASSWORD, "Test User")
    user.monthly_income = DEFAULT_PERSONA.monthly_income
    categoriser = app_categoriser(session)
    ledger = Ledger(session, user.id, categoriser)
    p = DEFAULT_PERSONA
    accounts = {
        "bank": ledger.add_account("bank", p.bank, p.bank_last4).id,
        "wallet": ledger.add_account("wallet", p.wallet, p.wallet_last4).id,
        "cash": ledger.add_account("cash", "Cash", None, "Cash in hand").id,
    }

    events = Generator(p, seed).generate(_months_back(today, months), today)
    created = 0
    for source in ("csv", "sms", "manual"):
        items = []
        for e in (e for e in events if e.source == source):
            txn = ParsedTxn(
                txn_date=e.txn_date,
                txn_time=e.txn_time,
                amount=e.amount,
                direction=e.direction,  # type: ignore[arg-type]
                channel=e.channel,  # type: ignore[arg-type]
                merchant_raw=e.description,
                note=e.note,
                parser="pakledger",
            )
            cat = categoriser.categorise(user.id, txn.merchant_raw, txn.note, txn.direction, txn.channel)
            items.append(Prepared(txn, accounts[e.account], cat.category_slug, cat.source, cat.merchant_id, None, False,
                                  cat.confidence))
        created += len(ledger.save(items, source)[0])
    # so the first page load already shows bills and unusual activity
    recurring_bills(session, user.id).refresh(today)
    alerts(session, user.id).refresh(today)
    return created
