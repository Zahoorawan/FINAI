import uuid
from datetime import date, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from finai.models import Account, AnomalyFlag, ImportBatch, RecurringSeries, Transaction

Direction = Literal["debit", "credit"]
Channel = Literal["card", "ibft", "raast", "wallet", "atm", "bill", "cash", "other"]


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)
    full_name: str = Field(min_length=1, max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    full_name: str
    language_pref: str
    monthly_income: Decimal | None


class ProfileIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    language_pref: Literal["en", "ur", "roman_ur"] | None = None
    monthly_income: Decimal | None = Field(default=None, ge=0)


class AccountIn(BaseModel):
    kind: Literal["bank", "wallet", "card", "cash"]
    institution: str = Field(min_length=1, max_length=80)
    last4: str | None = Field(default=None, pattern=r"^\d{3,4}$")
    nickname: str | None = Field(default=None, max_length=60)


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    institution: str
    last4: str | None
    nickname: str | None

    @classmethod
    def of(cls, a: Account) -> "AccountOut":
        return cls.model_validate(a)


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    slug: str
    name: str
    kind: str


class TransactionIn(BaseModel):
    account_id: uuid.UUID
    txn_date: date
    txn_time: time | None = None
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    direction: Direction = "debit"
    channel: Channel = "cash"
    merchant_raw: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=500)
    category_slug: str | None = None


class TransactionPatch(BaseModel):
    account_id: uuid.UUID | None = None
    txn_date: date | None = None
    amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    direction: Direction | None = None
    channel: Channel | None = None
    merchant_raw: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=500)
    category_slug: str | None = None


class TransactionOut(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    account_name: str
    txn_date: date
    txn_time: time | None
    amount: Decimal
    direction: str
    channel: str
    merchant: str | None
    merchant_raw: str | None
    note: str | None
    category_slug: str
    category_name: str
    category_source: str | None
    category_confidence: float | None
    created_via: str
    anomaly: str | None = None  # why the transaction looks unusual, while the flag is open

    @classmethod
    def of(cls, t: Transaction) -> "TransactionOut":
        account = t.account
        return cls(
            id=t.id,
            account_id=t.account_id,
            account_name=account.nickname or f"{account.institution}{' ··' + account.last4 if account.last4 else ''}",
            txn_date=t.txn_date,
            txn_time=t.txn_time,
            amount=t.amount,
            direction=t.direction,
            channel=t.channel,
            merchant=t.merchant.canonical_name if t.merchant else t.merchant_raw,
            merchant_raw=t.merchant_raw,
            note=t.note,
            category_slug=t.category.slug,
            category_name=t.category.name,
            category_source=t.category_source,
            category_confidence=t.category_confidence,
            created_via=t.created_via,
            anomaly=t.flag.detail if t.flag is not None and t.flag.status == "open" else None,
        )


class SmsImportIn(BaseModel):
    text: str = Field(min_length=1, max_length=50_000)
    account_id: uuid.UUID | None = None
    received_on: date | None = None


class ImportOut(BaseModel):
    id: uuid.UUID
    source: str
    status: str
    filename: str | None
    summary: dict
    rows: list[dict]

    @classmethod
    def of(cls, b: ImportBatch) -> "ImportOut":
        return cls(id=b.id, source=b.source, status=b.status, filename=b.filename, summary=b.summary, rows=b.rows)


class RowEditIn(BaseModel):
    index: int = Field(ge=0)
    include: bool = True
    category_slug: str | None = None
    account_id: uuid.UUID | None = None


class CommitIn(BaseModel):
    edits: list[RowEditIn] = []


class CommitOut(BaseModel):
    created: int
    duplicates: int


class ForecastDayOut(BaseModel):
    date: date
    actual: float | None
    forecast: float | None


class MonthForecastOut(BaseModel):
    year: int
    month: int
    spent_so_far: float
    projected_total: float
    low: float
    high: float
    model: str
    days: list[ForecastDayOut]


class CategoryForecastOut(BaseModel):
    slug: str
    name: str
    spent_so_far: float
    projected_total: float
    low: float
    high: float
    model: str


class RecurringOut(BaseModel):
    id: uuid.UUID
    label: str
    direction: str
    interval: str
    category_slug: str | None
    category_name: str | None
    expected_amount: Decimal
    monthly_amount: Decimal
    amount_varies: bool
    last_date: date
    last_amount: Decimal
    next_due: date
    previous_amount: Decimal | None
    price_changed_on: date | None
    occurrences: int
    status: str

    @classmethod
    def of(cls, s: RecurringSeries) -> "RecurringOut":
        per_month = {"weekly": Decimal(52) / Decimal(12), "monthly": Decimal(1), "yearly": Decimal(1) / Decimal(12)}
        return cls(
            id=s.id,
            label=s.merchant.canonical_name if s.merchant else s.label,
            direction=s.direction,
            interval=s.interval,
            category_slug=s.category.slug if s.category else None,
            category_name=s.category.name if s.category else None,
            expected_amount=s.expected_amount,
            monthly_amount=(s.expected_amount * per_month[s.interval]).quantize(Decimal("0.01")),
            amount_varies=s.amount_varies,
            last_date=s.last_date,
            last_amount=s.last_amount,
            next_due=s.next_due,
            previous_amount=s.previous_amount,
            price_changed_on=s.price_changed_on,
            occurrences=s.occurrences,
            status=s.status,
        )


class RecurringPatch(BaseModel):
    status: Literal["suggested", "confirmed", "dismissed"]


class AnomalyOut(BaseModel):
    id: uuid.UUID
    reason: str
    detail: str
    score: float
    transaction: TransactionOut

    @classmethod
    def of(cls, f: AnomalyFlag) -> "AnomalyOut":
        return cls(id=f.id, reason=f.reason, detail=f.detail, score=f.score, transaction=TransactionOut.of(f.transaction))
