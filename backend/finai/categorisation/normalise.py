import re

_CITIES = (
    "karachi|lahore|islamabad|rawalpindi|peshawar|quetta|multan|faisalabad|"
    "hyderabad|sialkot|gujranwala|abbottabad|mardan|pk|pak|pakistan"
)
_NOISE = [
    re.compile(r"\b(?:pos|ecom|e-com|purchase|payment|pmt|txn|trx|ref|tid|mid)\b[:#]?\s*\w*\d\w*", re.I),
    re.compile(r"\b\d{4,}\b"),  # terminal ids, card fragments, dates without separators
    re.compile(r"\*+\d*"),
    re.compile(rf"\b(?:{_CITIES})\b", re.I),
]
_PUNCT = re.compile(r"[^\w&' ]+")
_SPACES = re.compile(r"\s+")


def normalise_merchant(raw: str | None) -> str:
    """Lower-case a merchant string and strip terminal codes, cities and punctuation."""
    if not raw:
        return ""
    text = raw.lower()
    for pattern in _NOISE:
        text = pattern.sub(" ", text)
    text = _PUNCT.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def merchant_key(raw: str | None) -> str:
    """Stable key under which a user's category correction is remembered."""
    return normalise_merchant(raw)[:80]
