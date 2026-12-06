import re

from finai.ingestion.types import Channel

_CHANNEL_RULES: list[tuple[Channel, re.Pattern[str]]] = [
    ("atm", re.compile(r"\batm\b|cash withdrawal", re.I)),
    ("raast", re.compile(r"\braast\b", re.I)),
    ("bill", re.compile(r"\bbill\b|\b(?:k-electric|lesco|iesco|pesco|mepco|fesco|gepco|hesco|sngpl|ssgc|ptcl)\b", re.I)),
    ("ibft", re.compile(r"\bibft\b|funds? transfer|inter ?bank|\bift\b", re.I)),
    ("card", re.compile(r"\bcard\b|\bpos\b|\bpurchase\b|\becom\b", re.I)),
    ("wallet", re.compile(r"\bload\b|\bwallet\b|mobile account|jazz ?cash|easy ?paisa", re.I)),
]


def guess_channel(text: str, default: Channel = "other") -> Channel:
    """Payment channel from the words in an SMS or a statement description."""
    return next((channel for channel, rx in _CHANNEL_RULES if rx.search(text)), default)
