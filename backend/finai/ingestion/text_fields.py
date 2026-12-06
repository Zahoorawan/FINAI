"""Field parsers shared by the SMS and statement readers: money, dates, times."""

import re
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation

_MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec"

DATE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), "ymd"),
    (re.compile(rf"\b(\d{{1,2}})[-/ ]({_MONTHS})[a-z]*[-/ ,]+(\d{{2,4}})\b", re.I), "dMy"),
    (re.compile(rf"\b({_MONTHS})[a-z]*[ ](\d{{1,2}}),?[ ](\d{{4}})\b", re.I), "Mdy"),
    (re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})\b"), "dmy"),
]
_MONTH_NUMBERS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
_TIME = re.compile(r"\b(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([ap]\.?m\.?)?", re.I)
_MONEY_CLEAN = re.compile(r"[,\s]|(?:rs\.?|pkr)", re.I)


def parse_money(text: str | None) -> Decimal | None:
    """'1,234.50' -> 1234.50; '(500.00)' and '500.00 Dr' -> -500.00; '' -> None."""
    if text is None:
        return None
    raw = str(text).strip()
    if not raw or raw in {"-", "--"}:
        return None
    negative = raw.startswith("(") and raw.endswith(")") or raw.startswith("-")
    if re.search(r"\bdr\.?$", raw, re.I):
        negative = True
    raw = re.sub(r"\b(?:dr|cr)\.?$", "", raw, flags=re.I).strip("()- ")
    raw = _MONEY_CLEAN.sub("", raw)
    try:
        value = Decimal(raw)
    except InvalidOperation:
        return None
    return -value if negative else value


def _year(y: str) -> int:
    return int(y) + 2000 if len(y) == 2 else int(y)


def _month(name: str) -> int:
    return _MONTH_NUMBERS[name[:3].lower()]


def find_date(text: str) -> tuple[date, re.Match[str]] | None:
    """First date in the text. Numeric dates are read day-first, as in Pakistan."""
    best: tuple[date, re.Match[str]] | None = None
    for pattern, order in DATE_PATTERNS:
        for match in pattern.finditer(text):
            parts = match.groups()
            try:
                if order == "ymd":
                    value = date(int(parts[0]), int(parts[1]), int(parts[2]))
                elif order == "dMy":
                    value = date(_year(parts[2]), _month(parts[1]), int(parts[0]))
                elif order == "Mdy":
                    value = date(int(parts[2]), _month(parts[0]), int(parts[1]))
                else:
                    value = date(_year(parts[2]), int(parts[1]), int(parts[0]))
            except ValueError:
                continue
            if best is None or match.start() < best[1].start():
                best = (value, match)
            break
    return best


def parse_date(text: str | None) -> date | None:
    if not text:
        return None
    found = find_date(str(text))
    if found:
        return found[0]
    for fmt in ("%d%m%Y", "%Y%m%d"):
        try:
            return datetime.strptime(str(text).strip(), fmt).date()
        except ValueError:
            pass
    return None


def find_time(text: str) -> time | None:
    match = _TIME.search(text)
    if not match:
        return None
    hour, minute, second, meridiem = match.groups()
    h = int(hour)
    if meridiem:
        pm = meridiem.lower().startswith("p")
        h = (h % 12) + (12 if pm else 0)
    try:
        return time(h, int(minute), int(second or 0))
    except ValueError:
        return None
