import re
import uuid
from dataclasses import dataclass
from typing import Literal, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from finai.categorisation.normalise import merchant_key, normalise_merchant
from finai.models import Category, CategoryOverride, Merchant, MerchantAlias
from finai.reference_data import NOTE_KEYWORDS

Source = Literal["override", "merchant", "model", "keyword", "rule"]


class TextModel(Protocol):
    """A trained classifier (SetFit in production, TF-IDF + LR as a baseline)."""

    def predict(self, text: str) -> tuple[str, float]: ...


@dataclass(frozen=True)
class Categorisation:
    category_slug: str
    source: Source
    confidence: float
    merchant_id: uuid.UUID | None = None
    merchant_name: str | None = None


def _word_pattern(phrases: list[str]) -> re.Pattern[str]:
    ordered = sorted({p.strip().lower() for p in phrases if p.strip()}, key=len, reverse=True)
    return re.compile(r"(?<!\w)(" + "|".join(re.escape(p) for p in ordered) + r")(?:'?s)?(?!\w)")


class Categoriser:
    MODEL_MIN_CONFIDENCE = 0.55

    def __init__(self, session: Session, model: TextModel | None = None) -> None:
        self._session = session
        self._model = model
        self._category_ids = {slug: cid for cid, slug in session.execute(select(Category.id, Category.slug))}
        self._slugs = {cid: slug for slug, cid in self._category_ids.items()}

        rows = session.execute(
            select(MerchantAlias.alias, Merchant.id, Merchant.canonical_name, Merchant.default_category_id)
            .join(Merchant, MerchantAlias.merchant_id == Merchant.id)
        ).all()
        self._aliases = {alias.lower(): (mid, name, cat) for alias, mid, name, cat in rows}
        self._alias_re = _word_pattern(list(self._aliases)) if self._aliases else None

        self._keyword_to_slug = {kw: slug for slug, kws in NOTE_KEYWORDS.items() for kw in kws}
        self._keyword_re = _word_pattern(list(self._keyword_to_slug))

    def category_id(self, slug: str) -> uuid.UUID:
        return self._category_ids[slug]

    def slug_of(self, category_id: uuid.UUID) -> str:
        return self._slugs[category_id]

    def categorise(
        self,
        user_id: uuid.UUID,
        merchant_raw: str | None,
        note: str | None = None,
        direction: str = "debit",
        channel: str = "other",
    ) -> Categorisation:
        merchant = self._match_merchant(merchant_raw)
        merchant_id, merchant_name = (merchant[0], merchant[1]) if merchant else (None, None)

        override = self._override(user_id, merchant_name or merchant_raw)
        if override:
            return Categorisation(override, "override", 1.0, merchant_id, merchant_name)

        if merchant and merchant[2] and direction == "debit":
            return Categorisation(self._slugs[merchant[2]], "merchant", 0.95, merchant_id, merchant_name)

        text = " ".join(t for t in (merchant_raw, note) if t)
        if self._model and text:
            slug, confidence = self._model.predict(text)
            if confidence >= self.MODEL_MIN_CONFIDENCE and slug in self._category_ids:
                return Categorisation(slug, "model", confidence, merchant_id, merchant_name)

        keyword = self._keyword_re.search(text.lower()) if text else None
        if keyword:
            slug = self._keyword_to_slug[keyword.group(1)]
            either_way = slug in ("transfer_own", "cash")
            if either_way or (direction == "credit") == (slug in ("salary", "income_other", "transfer_in")):
                return Categorisation(slug, "keyword", 0.7, merchant_id, merchant_name)

        return Categorisation(self._rule(direction, channel), "rule", 0.3, merchant_id, merchant_name)

    def remember(self, user_id: uuid.UUID, merchant_raw: str | None, category_slug: str) -> None:
        """Store a correction so the same merchant gets this category next time."""
        merchant = self._match_merchant(merchant_raw)
        key = merchant_key(merchant[1] if merchant else merchant_raw)
        if not key:
            return
        existing = self._session.scalar(
            select(CategoryOverride).where(
                CategoryOverride.user_id == user_id, CategoryOverride.merchant_key == key
            )
        )
        if existing:
            existing.category_id = self._category_ids[category_slug]
        else:
            self._session.add(
                CategoryOverride(user_id=user_id, merchant_key=key, category_id=self._category_ids[category_slug])
            )

    def _match_merchant(self, merchant_raw: str | None) -> tuple[uuid.UUID, str, uuid.UUID | None] | None:
        if not merchant_raw or not self._alias_re:
            return None
        found = self._alias_re.search(normalise_merchant(merchant_raw)) or self._alias_re.search(merchant_raw.lower())
        return self._aliases[found.group(1)] if found else None

    def _override(self, user_id: uuid.UUID, merchant: str | None) -> str | None:
        key = merchant_key(merchant)
        if not key:
            return None
        category_id = self._session.scalar(
            select(CategoryOverride.category_id).where(
                CategoryOverride.user_id == user_id, CategoryOverride.merchant_key == key
            )
        )
        return self._slugs[category_id] if category_id else None

    @staticmethod
    def _rule(direction: str, channel: str) -> str:
        if direction == "credit":
            return "transfer_in"
        if channel == "atm":
            return "cash"
        if channel == "bill":
            return "utilities"
        return "other"
