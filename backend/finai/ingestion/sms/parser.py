"""SMS reading for Pakistani banks and wallets (report section 4.4.1).

`read_sms` takes one message and returns what it is and, for a transaction,
the extracted fields. Messages that are OTPs, promotions, failed or reversed
transactions or plain balance notices never produce a transaction (FR-07).

Extraction is field by field, so it works on formats it has not seen. Sender
profiles add the institution and its usual channel. An LLM fallback with a
strict JSON schema plugs in through `Extractor` once an API key is configured.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal, Protocol

from finai.ingestion.channels import guess_channel
from finai.ingestion.text_fields import find_date, find_time
from finai.ingestion.types import Channel, Direction, ParsedTxn

MessageKind = Literal["transaction", "otp", "promo", "failed", "balance", "unknown"]


@dataclass
class SmsResult:
    text: str
    kind: MessageKind
    txn: ParsedTxn | None = None


class Extractor(Protocol):
    def extract(self, text: str, received_on: date) -> ParsedTxn | None: ...


@dataclass(frozen=True)
class SenderProfile:
    institution: str
    pattern: re.Pattern[str]
    default_channel: Channel


SENDERS: list[SenderProfile] = [
    SenderProfile(name, re.compile(rx, re.I), channel)
    for name, rx, channel in [
        ("JazzCash", r"\bjazz\s?cash\b", "wallet"),
        ("Easypaisa", r"\beasy\s?paisa\b", "wallet"),
        ("SadaPay", r"\bsadapay\b", "wallet"),
        ("NayaPay", r"\bnayapay\b", "wallet"),
        ("Meezan Bank", r"\bmeezan\b", "other"),
        ("HBL", r"\bhbl\b|habib bank limited", "other"),
        ("UBL", r"\bubl\b|united bank", "other"),
        ("MCB", r"\bmcb\b", "other"),
        ("Allied Bank", r"\babl\b|allied bank", "other"),
        ("Bank Alfalah", r"\balfalah\b", "other"),
        ("Bank Al Habib", r"\bbahl\b|bank al ?habib", "other"),
        ("NBP", r"\bnbp\b|national bank", "other"),
        ("Faysal Bank", r"\bfaysal\b", "other"),
        ("Standard Chartered", r"standard chartered|\bscb\b", "other"),
        ("Askari Bank", r"\baskari\b", "other"),
    ]
]

_MONEY = r"(?:pkr|rs\.?)\s*(\d[\d,]*(?:\.\d{1,2})?)|(\d[\d,]*(?:\.\d{1,2})?)\s*(?:pkr|rs)\b"
_MONEY_RE = re.compile(_MONEY, re.I)
_BALANCE_CUE = re.compile(r"(?:bal(?:ance)?|avl\.?|available)\b[^.\d]{0,25}$", re.I)
_FEE_CUE = re.compile(r"(?:fee|charges?|limit|fed|tax)\b[^.\d]{0,12}$", re.I)

_OTP = re.compile(r"\b(?:otp|one[- ]time (?:password|pin|code)|verification code|do not share|never share)\b", re.I)
_PROMO = re.compile(
    r"\b(?:offer|cashback|discount|win|won|congratulations|t&cs? apply|avail|exclusive|"
    r"apply now|pre-?approved|dial \*|limited time|sale)\b",
    re.I,
)
_FAILED = re.compile(r"\b(?:failed|unsuccessful|declined|could not be processed|reversed|reversal|insufficient)\b", re.I)
_BALANCE_ONLY = re.compile(r"\b(?:available balance|balance) (?:as of|as on|is)\b", re.I)

_DEBIT_WORDS = re.compile(
    r"\b(?:debited|withdrawn|withdrawal|sent|paid|payment of|purchase|charged|deducted|spent|"
    r"transferred to|funds? transfer(?:red)? of|transfer of|load(?:ed)? to|bill paid)\b",
    re.I,
)
_CREDIT_WORDS = re.compile(r"\b(?:credited|received|deposited|deposit of|refund(?:ed)?|cashback of)\b", re.I)

_STOP = r"(?=\s+(?:on|using|via|from|dated|at\s+\d|for|with|ref|tid|trx|has|is|was)\b|[.,;(]|\s+\d{1,2}[-/ ]\w|\s+0\d{3}|$)"
_COUNTERPARTY = [
    re.compile(r"\((?P<name>[A-Za-z][A-Za-z .'&-]{2,40})\)"),
    re.compile(r"\bat\s+(?P<name>[A-Za-z0-9][\w .'&*-]{1,40}?)" + _STOP, re.I),
    re.compile(r"\bfor\s+(?P<name>[A-Za-z][\w .'&-]{1,30}?)\s+bill\b", re.I),
    re.compile(r"\bto\s+(?P<name>[A-Za-z][\w .'&-]{1,40}?)" + _STOP, re.I),
    re.compile(r"\bfrom\s+(?P<name>[A-Za-z][\w .'&-]{1,40}?)" + _STOP, re.I),
]
_NOT_A_NAME = re.compile(
    r"^(?:your|you|the|a/c|ac|account|acct|atm|card|mobile|wallet|easypaisa|jazzcash|hbl|ubl|mcb|meezan|"
    r"pos|ecom|raast|ibft)\b",
    re.I,
)
_ACCOUNT = re.compile(
    r"(?:a/c|acc(?:oun)?t|acct|card(?: ending(?: with| in)?)?)\s*(?:no\.?|number|#)?\s*:?\s*"
    r"(?P<tok>[\dxX*.]*\d{3,4})\b",
    re.I,
)
_MASKED = re.compile(r"(?<![\d*xX.])[*xX.]{2,}(?P<tok>\d{3,4})\b")
_REFERENCE = re.compile(
    r"\b(?:ref(?:erence)?|tid|trx\.?\s?id|txn\.?\s?id|transaction\s?id|stan|rrn)\s*(?:no\.?|#|id)?\s*[:#.]?\s*"
    r"(?P<ref>[A-Z0-9-]*\d[A-Z0-9-]{3,})",
    re.I,
)


def split_messages(blob: str) -> list[str]:
    """Split pasted text into messages: one per blank-line-separated block."""
    blocks = re.split(r"\n\s*\n", blob.replace("\r\n", "\n"))
    return [" ".join(b.split()) for b in blocks if b.strip()]


def classify(text: str) -> MessageKind:
    if _OTP.search(text):
        return "otp"
    if _FAILED.search(text):
        return "failed"
    has_money = bool(_MONEY_RE.search(text))
    moved = bool(_DEBIT_WORDS.search(text) or _CREDIT_WORDS.search(text))
    if _PROMO.search(text) and not (moved and re.search(r"\b(?:debited|credited|received|sent)\b", text, re.I)):
        return "promo"
    if has_money and moved:
        return "transaction"
    if has_money and _BALANCE_ONLY.search(text):
        return "balance"
    return "unknown"


def read_sms(text: str, received_on: date, fallback: Extractor | None = None) -> SmsResult:
    text = " ".join(text.split())
    kind = classify(text)
    if kind == "transaction":
        txn = _extract(text, received_on)
        if txn is None and fallback:
            txn = fallback.extract(text, received_on)
        return SmsResult(text, kind if txn else "unknown", txn)
    if kind == "unknown" and fallback:
        txn = fallback.extract(text, received_on)
        if txn:
            return SmsResult(text, "transaction", txn)
    return SmsResult(text, kind)


def _extract(text: str, received_on: date) -> ParsedTxn | None:
    amount, balance = _money(text)
    direction = _direction(text)
    if amount is None or amount <= 0 or direction is None:
        return None

    issues: list[str] = []
    found = find_date(text)
    if found:
        txn_date = found[0]
    else:
        txn_date = received_on
        issues.append("date not in message, used the day it was added")

    sender = next((s for s in SENDERS if s.pattern.search(text)), None)
    channel = guess_channel(text, sender.default_channel if sender else "other")

    return ParsedTxn(
        txn_date=txn_date,
        txn_time=find_time(text),
        amount=amount,
        direction=direction,
        channel=channel,
        merchant_raw=_counterparty(text, direction) or _salary(text, direction),
        account_hint=_account(text),
        institution=sender.institution if sender else None,
        reference=_reference(text),
        balance_after=balance,
        parser="sms.fields",
        issues=issues,
    )


def _money(text: str) -> tuple[Decimal | None, Decimal | None]:
    amount = balance = None
    for match in _MONEY_RE.finditer(text):
        value = Decimal((match.group(1) or match.group(2)).replace(",", ""))
        before = text[max(0, match.start() - 30) : match.start()]
        if _BALANCE_CUE.search(before):
            balance = balance if balance is not None else value
        elif _FEE_CUE.search(before):
            continue
        elif amount is None:
            amount = value
    return amount, balance


def _direction(text: str) -> Direction | None:
    debit = _DEBIT_WORDS.search(text)
    credit = _CREDIT_WORDS.search(text)
    if debit and credit:
        if re.search(r"\b(?:transferred|credited) to your\b", text, re.I):
            return "credit"
        return "debit" if debit.start() < credit.start() else "credit"
    if debit:
        return "debit"
    if credit:
        return "credit"
    return None


def _counterparty(text: str, direction: Direction) -> str | None:
    patterns = _COUNTERPARTY
    if direction == "credit":
        patterns = [_COUNTERPARTY[0], _COUNTERPARTY[4], *_COUNTERPARTY[1:4]]
    for pattern in patterns:
        for match in pattern.finditer(text):
            name = " ".join(match.group("name").split()).strip(" .-*")
            if len(name) >= 2 and not _NOT_A_NAME.match(name) and not re.fullmatch(r"[\d\s*xX-]+", name):
                return name
    return None


def _salary(text: str, direction: Direction) -> str | None:
    if direction == "credit" and re.search(r"\b(?:salary|payroll)\b", text, re.I):
        return "Salary"
    return None


def _account(text: str) -> str | None:
    match = _ACCOUNT.search(text) or _MASKED.search(text)
    if not match:
        return None
    digits = re.sub(r"\D", "", match.group("tok"))
    return digits[-4:] if len(digits) >= 3 else None


def _reference(text: str) -> str | None:
    match = _REFERENCE.search(text)
    return match.group("ref") if match else None
