"""Calendar features for daily spending: weekday, payday, month end, Ramadan and Eid.

The Islamic dates come from PakLedger's calendar, the one source of those dates.
"""

from datetime import date, timedelta

from pakledger.generator import EID_UL_ADHA, EID_UL_FITR, RAMADAN

_EIDS = sorted(EID_UL_FITR + EID_UL_ADHA)


def _month_end(d: date) -> date:
    first_next = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return first_next - timedelta(days=1)


def features(d: date) -> list[float]:
    """[weekday, day of month, days to month end, payday window, Ramadan, days to next Eid (capped at 30)]."""
    ramadan = any(a <= d <= b for a, b in RAMADAN)
    to_eid = next(((e - d).days for e in _EIDS if e >= d), 99)
    return [
        float(d.weekday()),
        float(d.day),
        float((_month_end(d) - d).days),
        1.0 if d.day <= 3 else 0.0,
        1.0 if ramadan else 0.0,
        float(min(to_eid, 30)),
    ]


def month_end(d: date) -> date:
    return _month_end(d)
