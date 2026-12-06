import uuid
from datetime import date, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from finai.models import Account, ImportBatch, Transaction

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
