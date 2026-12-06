"""Load reference data (categories, merchants, aliases). Safe to run repeatedly."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from finai.models import Category, Merchant, MerchantAlias
from finai.reference_data import CATEGORIES, MERCHANTS


def seed_reference_data(session: Session) -> None:
    categories = {c.slug: c for c in session.scalars(select(Category))}
    for slug, name, kind, hies in CATEGORIES:
        if slug in categories:
            categories[slug].name, categories[slug].kind, categories[slug].hies_group = name, kind, hies
        else:
            categories[slug] = Category(slug=slug, name=name, kind=kind, hies_group=hies)
            session.add(categories[slug])
    session.flush()

    merchants = {m.canonical_name: m for m in session.scalars(select(Merchant))}
    known_aliases = set(session.scalars(select(MerchantAlias.alias)))
    for name, slug, merchant_type, aliases in MERCHANTS:
        merchant = merchants.get(name)
        if merchant is None:
            merchant = Merchant(canonical_name=name)
            session.add(merchant)
        merchant.default_category_id = categories[slug].id
        merchant.merchant_type = merchant_type
        for alias in aliases:
            if alias not in known_aliases:
                merchant.aliases.append(MerchantAlias(alias=alias))
                known_aliases.add(alias)
    session.flush()
