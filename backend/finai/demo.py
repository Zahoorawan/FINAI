"""Development-only demo account filled with PakLedger synthetic data.

    python -m finai.cli seed-demo

Creates (or recreates) test@gmail.com / 12345678 with about six months of a
synthetic Islamabad salaried persona's transactions. Never run in production.
"""

from datetime import date, timedelta
from decimal import Decimal

from pakledger.generator import DEFAULT_PERSONA, Generator
from pakledger.personas import Persona
from sqlalchemy import select
from sqlalchemy.orm import Session

from finai.anomalies import alerts
from finai.auth.service import register
from finai.budgets import budgets
from finai.categorisation import app_categoriser
from finai.goals import goals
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
    return seed_persona(session, DEMO_EMAIL, DEMO_PASSWORD, "Test User", DEFAULT_PERSONA, today, months, seed)[1]


def seed_persona(session: Session, email: str, password: str, full_name: str, p: Persona,
                 today: date | None = None, months: int = 6, seed: int = 7) -> tuple[User, int]:
    """(Re)create an account filled with one PakLedger persona's months, bills, alerts, budgets and goals."""
    today = today or date.today()
    existing = session.scalar(select(User).where(User.email == email))
    if existing:
        session.delete(existing)
        session.flush()

    user = register(session, email, password, full_name)
    user.monthly_income = p.monthly_income
    categoriser = app_categoriser(session)
    ledger = Ledger(session, user.id, categoriser)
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
    _plans(session, user.id, today)
    return user, created


def _plans(session: Session, user_id, today: date) -> None:
    """A few budgets from the suggestions, one of them tight enough to be likely over, and two goals."""
    store = budgets(session, user_id)
    for s in store.suggest(today)[:6]:
        store.set(s.category_slug, Decimal(s.monthly_limit))
    # Tighten one everyday category so the demo shows an early warning: the highest round limit,
    # above what is already spent, that the warning reads as likely to be passed.
    fixed = {"rent", "family", "utilities", "education", "charity"}
    for status in sorted(store.status(today), key=lambda s: -s.assessment.spent):
        b, a = status.budget, status.assessment
        if b.category is None or b.category.slug in fixed or a.spent < 1_000:
            continue
        original = b.monthly_limit
        tight = [Decimal(v) for v in range(int(a.spent // 500 + 1) * 500, int(original), 500)]
        for limit in reversed(tight):
            store.update(b.id, limit)
            if next(s for s in store.status(today) if s.budget.id == b.id).assessment.state == "likely_over":
                break
        else:
            store.update(b.id, original)
            continue
        break

    plans = goals(session, user_id)
    umrah = plans.create("Umrah for Ammi", Decimal(450_000), today + timedelta(days=400), Decimal(80_000))
    for back in (60, 30):
        plans.contribute(umrah.id, Decimal(15_000), today - timedelta(days=back), "Saved from salary")
    plans.create("Emergency fund", Decimal(300_000), today + timedelta(days=210), Decimal(120_000))
