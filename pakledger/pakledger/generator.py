"""PakLedger v1: one seeded synthetic person's ledger.

Rules, not an LLM, decide every amount and date, so the data is reproducible
from the seed. Calibration targets (HIES 2024-25 shares, SBP channel mix) are
in `calibration.py`; this module produces the events.
"""

import random
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

# Islamic calendar dates as observed in Pakistan (approximate, +-1 day by moon sighting).
RAMADAN = [(date(2025, 3, 2), date(2025, 3, 30)), (date(2026, 2, 19), date(2026, 3, 20)), (date(2027, 2, 8), date(2027, 3, 9))]
EID_UL_FITR = [date(2025, 3, 31), date(2026, 3, 21), date(2027, 3, 10)]
EID_UL_ADHA = [date(2025, 6, 7), date(2026, 5, 27), date(2027, 5, 17)]


@dataclass(frozen=True)
class Persona:
    name: str
    city: str
    monthly_income: int
    employer: str
    disco: str  # electricity company
    gas: str
    isp: str
    landlord: str
    rent: int
    bank: str = "HBL"
    bank_last4: str = "4821"
    wallet: str = "JazzCash"
    wallet_last4: str = "7710"


DEFAULT_PERSONA = Persona(
    name="Test User",
    city="Islamabad",
    monthly_income=185_000,
    employer="NETSOL TECHNOLOGIES",
    disco="IESCO",
    gas="SNGPL",
    isp="Nayatel",
    landlord="MALIK RIAZ",
    rent=38_000,
)


@dataclass
class Event:
    """One ground-truth transaction."""

    account: str  # "bank", "wallet" or "cash"
    txn_date: date
    txn_time: time | None
    description: str
    amount: Decimal
    direction: str
    channel: str
    category: str
    note: str | None = None
    source: str = "csv"  # how it reaches FinAI: csv, sms or manual
    is_recurring: bool = False
    anomaly: str | None = None
    tags: list[str] = field(default_factory=list)


def _in(d: date, spans: list[tuple[date, date]]) -> bool:
    return any(a <= d <= b for a, b in spans)


def _near(d: date, days: list[date], before: int, after: int = 0) -> bool:
    return any(x - timedelta(days=before) <= d <= x + timedelta(days=after) for x in days)


class Generator:
    def __init__(self, persona: Persona = DEFAULT_PERSONA, seed: int = 7) -> None:
        self.p = persona
        self.rng = random.Random(seed)

    # ---- helpers --------------------------------------------------------------------

    def _amt(self, low: float, high: float, step: int = 10) -> Decimal:
        value = self.rng.uniform(low, high)
        return Decimal(int(round(value / step) * step))

    def _t(self, start: int = 8, end: int = 22) -> time:
        return time(self.rng.randint(start, end), self.rng.randint(0, 59))

    def _paise(self, value: Decimal) -> Decimal:
        """Card and bill amounts often carry paisa."""
        return (value + Decimal(self.rng.randint(0, 99)) / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)

    # ---- generation -----------------------------------------------------------------

    def generate(self, start: date, end: date) -> list[Event]:
        events: list[Event] = []
        d = start
        while d <= end:
            events.extend(self._day(d))
            d += timedelta(days=1)
        events.extend(self._anomalies(events))
        events.sort(key=lambda e: (e.txn_date, e.txn_time or time(0)))
        return events

    def _day(self, d: date) -> list[Event]:
        p, r = self.p, self.rng
        out: list[Event] = []
        ramadan = _in(d, RAMADAN)
        pre_eid = _near(d, EID_UL_FITR + EID_UL_ADHA, before=10)
        summer = d.month in (5, 6, 7, 8, 9)
        winter = d.month in (12, 1, 2)
        dow = d.weekday()

        # Monthly fixed flows
        if d.day == 1:
            out.append(Event("bank", d, time(9, 5), f"SALARY CREDIT {p.employer}", Decimal(p.monthly_income), "credit", "ibft", "salary", is_recurring=True))
        if d.day == 2:
            out.append(Event("bank", d, self._t(10, 13), f"IBFT TO OWN {p.wallet} WALLET", Decimal(30_000), "debit", "ibft", "transfer_own", is_recurring=True))
            out.append(Event("wallet", d, self._t(10, 13), f"Received from own {p.bank} account", Decimal(30_000), "credit", "wallet", "transfer_own", source="sms", is_recurring=True))
            out.append(Event("wallet", d, self._t(13, 20), "Money sent to AMMI", Decimal(15_000), "debit", "wallet", "family", note="ammi ko", source="sms", is_recurring=True))
        if d.day == 3:
            out.append(Event("bank", d, self._t(10, 12), f"RAAST P2P TO {p.landlord}", Decimal(p.rent), "debit", "raast", "rent", note="kiraya", is_recurring=True))
        if d.day == 6:
            out.append(Event("bank", d, self._t(), f"{p.isp.upper()} INTERNET BILL", Decimal(3_499), "debit", "bill", "mobile_internet", is_recurring=True))
        if d.day == 12:
            base = 4_200 * (2.6 if summer else 0.8 if winter else 1.3)
            out.append(Event("bank", d, self._t(), f"{p.disco} ELECTRICITY BILL", self._amt(base * 0.85, base * 1.15, 1), "debit", "bill", "utilities", is_recurring=True))
        if d.day == 14:
            base = 1_100 * (3.2 if winter else 1.0)
            out.append(Event("wallet", d, self._t(), f"{p.gas} gas bill payment", self._amt(base * 0.8, base * 1.2, 1), "debit", "bill", "utilities", source="sms", is_recurring=True))
        if d.day == 18:
            out.append(Event("bank", d, time(3, 12), "NETFLIX.COM ECOM", Decimal("1100.00"), "debit", "card", "subscriptions", is_recurring=True))
        if d.day == 22:
            out.append(Event("bank", d, time(4, 40), "SPOTIFY PK ECOM", Decimal("299.00"), "debit", "card", "subscriptions", is_recurring=True))
        if d.day in (5, 19):
            out.append(Event("bank", d, self._t(17, 21), "ATM CASH WITHDRAWAL F-10 MARKAZ", self._amt(5_000, 10_000, 1000), "debit", "atm", "cash"))
        if d.day == 25:
            out.append(Event("wallet", d, self._t(), "Donation to EDHI FOUNDATION", self._amt(500, 2_000, 100), "debit", "wallet", "charity", source="sms"))

        # Weekly patterns
        if dow == 5:  # Saturday big grocery shop
            store = r.choice(["IMTIAZ SUPER MARKET", "AL-FATAH", "CARREFOUR CENTAURUS", "GREEN VALLEY F-10"])
            high = 10_000 if ramadan else 7_500
            out.append(Event("bank", d, self._t(11, 20), f"POS PURCHASE {store}", self._paise(self._amt(4_000, high)), "debit", "card", "groceries"))
        if dow in (1, 4):  # small cash kiryana
            out.append(Event("cash", d, self._t(), "Bashir Kiryana Store", self._amt(300, 900), "debit", "cash", "groceries", note="sabzi doodh", source="manual"))
        if dow == 0 and r.random() < 0.6:
            out.append(Event("wallet", d, self._t(), "Jazz mobile load", Decimal(r.choice([500, 600, 1000])), "debit", "wallet", "mobile_internet", source="sms"))
        if dow == 2 and r.random() < 0.8:
            out.append(Event("bank", d, self._t(8, 20), "PSO FUEL STATION F-11", self._paise(self._amt(2_500, 4_500)), "debit", "card", "transport"))

        # Daily chance events
        delivery_p = 0.08 if ramadan else 0.17
        if r.random() < delivery_p:
            when = self._t(19, 23) if ramadan else self._t(12, 23)
            out.append(Event("bank", d, when, "FOODPANDA ORDER", self._paise(self._amt(700, 2_000)), "debit", "card", "dining"))
        if dow in (4, 5) and r.random() < 0.3:
            place = r.choice(["KABABJEES", "SAVOUR FOODS", "KFC F-7", "MONAL", "GLORIA JEANS"])
            out.append(Event("bank", d, self._t(18, 23), f"POS PURCHASE {place}", self._paise(self._amt(1_200, 4_500)), "debit", "card", "dining"))
        if dow < 5 and r.random() < 0.35:
            app = r.choice(["CAREEM", "INDRIVE", "YANGO"])
            out.append(Event("wallet", d, self._t(8, 21), f"{app} ride payment", self._amt(280, 950), "debit", "wallet", "transport", source="sms"))
        if r.random() < 0.05:
            out.append(Event("bank", d, self._t(), "POS PURCHASE D WATSON F-10", self._paise(self._amt(600, 4_500)), "debit", "card", "health"))
        if r.random() < (0.22 if pre_eid else 0.04):
            shop = r.choice(["KHAADI", "OUTFITTERS", "SAPPHIRE", "BATA", "J. JUNAID JAMSHED"])
            out.append(Event("bank", d, self._t(14, 22), f"POS PURCHASE {shop}", self._paise(self._amt(2_500, 11_000)), "debit", "card", "clothing"))
        if r.random() < 0.03:
            out.append(Event("bank", d, self._t(), "DARAZ.PK ECOM", self._paise(self._amt(1_200, 7_000)), "debit", "card", "clothing"))
        if dow == 6 and r.random() < 0.25:
            out.append(Event("bank", d, self._t(15, 22), "CINEPAX GIGA MALL", self._amt(1_400, 3_200), "debit", "card", "entertainment"))
        if dow < 5 and r.random() < 0.3:
            out.append(Event("cash", d, self._t(13, 18), "Chai and lunch", self._amt(250, 700), "debit", "cash", "dining", note="chai lunch", source="manual"))

        # Calendar events
        if d in EID_UL_FITR or d in EID_UL_ADHA:
            out.append(Event("wallet", d, self._t(9, 12), "Eidi sent to family", self._amt(5_000, 12_000, 1000), "debit", "wallet", "family", note="eidi", source="sms"))
        if ramadan and d == next(a for a, b in RAMADAN if a <= d <= b) + timedelta(days=20):
            out.append(Event("bank", d, self._t(), "IBFT TO SAYLANI WELFARE TRUST", Decimal(round(self.p.monthly_income * 0.025, -2)), "debit", "ibft", "charity", note="zakat"))
        return out

    def _anomalies(self, events: list[Event]) -> list[Event]:
        """About 1% injected anomalies with known types."""
        r = self.rng
        card = [e for e in events if e.channel == "card" and e.category in ("dining", "groceries")]
        out: list[Event] = []
        for e in r.sample(card, k=max(1, len(card) // 120)):
            out.append(Event(e.account, e.txn_date, e.txn_time, e.description, e.amount, "debit", "card", e.category, anomaly="duplicate_charge"))
        days = sorted({e.txn_date for e in events})
        if days:
            d = r.choice(days[len(days) // 2 :])
            out.append(Event("bank", d, time(2, 47), "POS PURCHASE ELECTRO HUB INTL", Decimal("68450.00"), "debit", "card", "household", anomaly="large_new_merchant_odd_hour"))
        return out
