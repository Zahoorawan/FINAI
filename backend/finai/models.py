"""Database schema (report Chapter 5).

Money is NUMERIC(14,2), keys are UUIDs, timestamps are UTC with time zone.
Amounts are always positive; `direction` gives the sign (business rule ii).
"""

import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    REAL,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from finai.db import Base

Money = Numeric(14, 2)


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def _user_fk() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("language_pref in ('en','ur','roman_ur')"),)

    id: Mapped[uuid.UUID] = _pk()
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(Text)
    language_pref: Mapped[str] = mapped_column(String(10), default="en")
    monthly_income: Mapped[Decimal | None] = mapped_column(Money)
    whatsapp_phone_hash: Mapped[str | None] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = _created()


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (CheckConstraint("kind in ('bank','wallet','card','cash')"),)

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    kind: Mapped[str] = mapped_column(String(10))
    institution: Mapped[str] = mapped_column(Text)
    last4: Mapped[str | None] = mapped_column(String(4))
    nickname: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class Category(Base):
    """Reference data: ~17 spending groups aligned with HIES, plus income groups."""

    __tablename__ = "categories"
    __table_args__ = (CheckConstraint("kind in ('expense','income','transfer')"),)

    id: Mapped[uuid.UUID] = _pk()
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(10))
    hies_group: Mapped[str | None] = mapped_column(Text)


class Merchant(Base):
    __tablename__ = "merchants"

    id: Mapped[uuid.UUID] = _pk()
    canonical_name: Mapped[str] = mapped_column(Text, unique=True)
    default_category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT")
    )
    merchant_type: Mapped[str | None] = mapped_column(Text)
    aliases: Mapped[list["MerchantAlias"]] = relationship(
        back_populates="merchant", cascade="all, delete-orphan"
    )


class MerchantAlias(Base):
    __tablename__ = "merchant_aliases"

    id: Mapped[uuid.UUID] = _pk()
    merchant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("merchants.id", ondelete="CASCADE"))
    alias: Mapped[str] = mapped_column(Text, unique=True)
    merchant: Mapped[Merchant] = relationship(back_populates="aliases")


class CategoryOverride(Base):
    """A user's correction, applied first for the same merchant (FR-12)."""

    __tablename__ = "category_overrides"
    __table_args__ = (UniqueConstraint("user_id", "merchant_key"),)

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    merchant_key: Mapped[str] = mapped_column(Text)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = _created()


class ImportBatch(Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint("source in ('pdf','csv','sms','whatsapp')"),
        CheckConstraint("status in ('preview','committed','discarded')"),
    )

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE")
    )
    source: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="preview")
    filename: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    rows: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = _created()


class RawMessage(Base):
    """Every pasted or forwarded SMS, kept with how it was classified."""

    __tablename__ = "raw_messages"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("import_batches.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20))
    parser: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key"),
        CheckConstraint("amount > 0"),
        CheckConstraint("direction in ('debit','credit')"),
        CheckConstraint("channel in ('card','ibft','raast','wallet','atm','bill','cash','other')"),
        CheckConstraint("created_via in ('pdf','csv','sms','whatsapp','manual','voice')"),
    )

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="SET NULL")
    )
    txn_date: Mapped[date] = mapped_column(Date, index=True)
    txn_time: Mapped[time | None] = mapped_column(Time)
    amount: Mapped[Decimal] = mapped_column(Money)
    direction: Mapped[str] = mapped_column(String(6))
    channel: Mapped[str] = mapped_column(String(6), default="other")
    merchant_raw: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    merchant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("merchants.id", ondelete="SET NULL")
    )
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.id", ondelete="RESTRICT"))
    category_source: Mapped[str | None] = mapped_column(String(10))
    category_confidence: Mapped[float | None] = mapped_column(REAL)
    balance_after: Mapped[Decimal | None] = mapped_column(Money)
    reference: Mapped[str | None] = mapped_column(Text)
    anomaly_score: Mapped[float | None] = mapped_column(REAL)
    dedupe_key: Mapped[str] = mapped_column(Text)
    created_via: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = _created()

    category: Mapped[Category] = relationship(lazy="joined")
    account: Mapped[Account] = relationship(lazy="joined")
    merchant: Mapped[Merchant | None] = relationship(lazy="joined")
    flag: Mapped["AnomalyFlag | None"] = relationship("AnomalyFlag", lazy="joined", viewonly=True, uselist=False)


class RecurringSeries(Base):
    """A repeating payment found in a user's ledger: rent, a bill, a subscription, salary."""

    __tablename__ = "recurring_series"
    __table_args__ = (
        UniqueConstraint("user_id", "key", "direction", "interval"),
        CheckConstraint("interval in ('weekly','monthly','yearly')"),
        CheckConstraint("status in ('suggested','confirmed','dismissed')"),
        CheckConstraint("direction in ('debit','credit')"),
    )

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    key: Mapped[str] = mapped_column(Text)
    direction: Mapped[str] = mapped_column(String(6))
    interval: Mapped[str] = mapped_column(String(8))
    label: Mapped[str] = mapped_column(Text)
    merchant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("merchants.id", ondelete="SET NULL"))
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))
    expected_amount: Mapped[Decimal] = mapped_column(Money)
    amount_varies: Mapped[bool] = mapped_column(Boolean, default=False)
    last_date: Mapped[date] = mapped_column(Date)
    last_amount: Mapped[Decimal] = mapped_column(Money)
    next_due: Mapped[date] = mapped_column(Date)
    previous_amount: Mapped[Decimal | None] = mapped_column(Money)  # before the latest price change
    price_changed_on: Mapped[date | None] = mapped_column(Date)
    occurrences: Mapped[int]
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(10), default="suggested")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    category: Mapped[Category | None] = relationship(lazy="joined")
    merchant: Mapped[Merchant | None] = relationship(lazy="joined")


class AnomalyFlag(Base):
    """A transaction that looks wrong, with the reason shown to the user."""

    __tablename__ = "anomaly_flags"
    __table_args__ = (CheckConstraint("status in ('open','dismissed')"),)

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), unique=True
    )
    reason: Mapped[str] = mapped_column(String(24))
    detail: Mapped[str] = mapped_column(Text)
    score: Mapped[float] = mapped_column(REAL)
    status: Mapped[str] = mapped_column(String(10), default="open")
    created_at: Mapped[datetime] = _created()

    transaction: Mapped[Transaction] = relationship(lazy="joined", foreign_keys=[transaction_id])


class Budget(Base):
    """A monthly spending limit for one expense category, or for all spending when category_id is null."""

    __tablename__ = "budgets"
    __table_args__ = (
        CheckConstraint("monthly_limit > 0"),
        Index("uq_budgets_user_category", "user_id", "category_id", unique=True,
              postgresql_where=text("category_id IS NOT NULL")),
        Index("uq_budgets_user_overall", "user_id", unique=True, postgresql_where=text("category_id IS NULL")),
    )

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"))
    monthly_limit: Mapped[Decimal] = mapped_column(Money)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    category: Mapped[Category | None] = relationship(lazy="joined")


class Goal(Base):
    """Something the user is saving towards."""

    __tablename__ = "goals"
    __table_args__ = (CheckConstraint("target_amount > 0"), CheckConstraint("starting_amount >= 0"))

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    name: Mapped[str] = mapped_column(Text)
    target_amount: Mapped[Decimal] = mapped_column(Money)
    target_date: Mapped[date] = mapped_column(Date)
    starting_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))
    created_at: Mapped[datetime] = _created()

    contributions: Mapped[list["GoalContribution"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="GoalContribution.contributed_on"
    )


class GoalContribution(Base):
    """Money put towards a goal: typed in, or a transfer to a savings account picked from the ledger."""

    __tablename__ = "goal_contributions"
    __table_args__ = (CheckConstraint("amount > 0"),)

    id: Mapped[uuid.UUID] = _pk()
    goal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    contributed_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), unique=True
    )
    created_at: Mapped[datetime] = _created()


class Conversation(Base):
    """One chat with the assistant. Messages keep the model's own turns verbatim so tool calls replay."""

    __tablename__ = "agent_conversations"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    title: Mapped[str] = mapped_column(Text, default="New chat")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="ChatMessage.seq", lazy="selectin"
    )


class ChatMessage(Base):
    """A turn: the user's text, the model's reply (with any tool calls), tool results, or a note
    the app adds (a confirmed or cancelled action). `content` is provider-neutral JSON; `raw`
    keeps the provider's own turn when it must be sent back unchanged (Gemini thought signatures)."""

    __tablename__ = "agent_messages"

    id: Mapped[uuid.UUID] = _pk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agent_conversations.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int]
    role: Mapped[str] = mapped_column(String(10))  # user, model, tool, note
    content: Mapped[dict] = mapped_column(JSONB, default=dict)
    raw: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created()

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class PendingAction(Base):
    """A change the assistant proposed. Nothing is written until the user confirms it."""

    __tablename__ = "agent_actions"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agent_conversations.id", ondelete="CASCADE"))
    tool: Mapped[str] = mapped_column(String(40))
    args: Mapped[dict] = mapped_column(JSONB)
    summary: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending, done, cancelled, failed
    result: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _created()


class WhatsAppLink(Base):
    """A FinAI account's WhatsApp number, and the code that links it ("link 123456" from WhatsApp)."""

    __tablename__ = "whatsapp_links"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    wa_id: Mapped[str | None] = mapped_column(String(32), unique=True)  # the number, digits only, once linked
    profile_name: Mapped[str | None] = mapped_column(Text)
    code_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    linked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_inbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # opens the 24-hour window
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_conversations.id", ondelete="SET NULL"))
    alerts: Mapped[bool] = mapped_column(Boolean, default=False)
    alerts_sent: Mapped[list] = mapped_column(JSONB, default=list)  # keys of alerts already sent, recent ones
    last_send_error: Mapped[str | None] = mapped_column(Text)  # why WhatsApp refused the last reply, if it did
    created_at: Mapped[datetime] = _created()


class WhatsAppMessage(Base):
    """Every message id seen from Meta, so a redelivered webhook is handled once."""

    __tablename__ = "whatsapp_messages"

    id: Mapped[uuid.UUID] = _pk()
    wa_message_id: Mapped[str] = mapped_column(String(128), unique=True)
    wa_id: Mapped[str] = mapped_column(String(32), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = _created()


class Reminder(Base):
    """Something the user asked to be reminded of, once or on repeat (milestone 11)."""

    __tablename__ = "reminders"
    __table_args__ = (CheckConstraint("repeat in ('none','daily','weekly','monthly')"),
                      CheckConstraint("amount IS NULL OR amount > 0"))

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    text: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)  # the next (or only) time it is due
    repeat: Mapped[str] = mapped_column(String(10), default="none")
    month_day: Mapped[int | None] = mapped_column()  # monthly: the day asked for, kept when a month is shorter
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # pushes this occurrence back
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # a one-off reminder that is finished
    notified_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # the time last sent on WhatsApp
    created_via: Mapped[str] = mapped_column(String(20), default="web")  # web, assistant, whatsapp, voice
    created_at: Mapped[datetime] = _created()
