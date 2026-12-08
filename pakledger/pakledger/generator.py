"""PakLedger v2: seeded synthetic ledgers for four Pakistani personas.

Rules, not an LLM, decide every amount and date, so a ledger is reproducible
from (persona, seed). Each month the generator turns the persona's consumption
budget into category budgets with the HIES 2024-25 shares (calibration.py),
places the fixed payments (rent, bills, fees, subscriptions) and spreads the
rest over purchases at merchants from the ~300-merchant pool. Income,
transfers, charity, cash withdrawals, the Islamic calendar and a few injected
anomalies are added around that.
"""

import random
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from pakledger.calibration import GROUP_OF, group_targets
from pakledger.merchants import BILLERS, BY_NAME, Merchant, in_category
from pakledger.personas import DEFAULT_PERSONA, Persona
from pakledger.text import describe, note_for, person_name

# Islamic calendar dates as observed in Pakistan (approximate, +-1 day by moon sighting).
RAMADAN = [
    (date(2024, 3, 12), date(2024, 4, 9)),
    (date(2025, 3, 2), date(2025, 3, 30)),
    (date(2026, 2, 19), date(2026, 3, 20)),
    (date(2027, 2, 8), date(2027, 3, 9)),
    (date(2028, 1, 28), date(2028, 2, 26)),
]
EID_UL_FITR = [date(2024, 4, 10), date(2025, 3, 31), date(2026, 3, 21), date(2027, 3, 10), date(2028, 2, 27)]
EID_UL_ADHA = [date(2024, 6, 17), date(2025, 6, 7), date(2026, 5, 27), date(2027, 5, 17), date(2028, 5, 5)]

# Subscriptions and internet bills go up from this date (the price changes the recurring
# detector should flag).
PRICE_RISE = date(2025, 7, 1)
PRICE_RISE_FACTOR = Decimal("1.15")

__all__ = ["DEFAULT_PERSONA", "Event", "Generator", "Persona", "RAMADAN", "EID_UL_FITR", "EID_UL_ADHA"]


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
    source: str = "csv"  # how it reaches FinAI: csv (statement), sms or manual
    is_recurring: bool = False
    anomaly: str | None = None
    tags: list[str] = field(default_factory=list)
    merchant: str | None = None  # canonical merchant name, None for people and banks
    payee: str | None = None  # the name an SMS would show
    note_lang: str | None = None  # roman_urdu or english when there is a note


_SOURCE = {"bank": "csv", "wallet": "sms", "cash": "manual"}

# Smallest typical purchase per category (PKR): fewer, larger purchases when a budget is thin.
_FLOOR = {"groceries": 250, "dining": 250, "transport": 200, "health": 300, "clothing": 1_200, "household": 400,
          "entertainment": 400, "personal_care": 300, "mobile_internet": 150, "education": 300}


def _in(d: date, spans: list[tuple[date, date]]) -> bool:
    return any(a <= d <= b for a, b in spans)


def _month_days(year: int, month: int) -> list[date]:
    d = date(year, month, 1)
    out = []
    while d.month == month:
        out.append(d)
        d += timedelta(days=1)
    return out


class Generator:
    def __init__(self, persona: Persona = DEFAULT_PERSONA, seed: int = 7) -> None:
        self.p = persona
        self.rng = random.Random(f"{persona.key}:{seed}")
        targets = group_targets(persona.tilt)
        self._weekly_text: dict[str, tuple[str, str]] = {}
        self._payday: date | None = None  # the month's biggest income, for payday_pull
        self._targets = targets
        # Each persona has favourite merchants: a fixed shuffled order with Zipf-like weights.
        self._favourites: dict[str, tuple[list[Merchant], list[float]]] = {}
        for category in sorted(set(GROUP_OF) | {"charity"}):
            pool = [m for m in in_category(category, persona.city) if m.name not in BILLERS]
            self.rng.shuffle(pool)
            self._favourites[category] = (pool, [1 / (i + 1) ** 0.9 for i in range(len(pool))])

    # ---- helpers --------------------------------------------------------------------

    def _round(self, value: float, step: int = 10) -> Decimal:
        return Decimal(max(step, int(round(value / step) * step)))

    def _paise(self, value: Decimal) -> Decimal:
        return (value + Decimal(self.rng.randint(0, 99)) / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)

    def _t(self, start: int = 8, end: int = 22) -> time:
        return time(self.rng.randint(start, end), self.rng.randint(0, 59))

    def _pick(self, category: str) -> Merchant:
        pool, weights = self._favourites[category]
        return self.rng.choices(pool, weights)[0]

    def _ev(self, account: str, d: date, desc: str, amount, direction: str, channel: str, category: str, **kw) -> Event:
        kw.setdefault("source", _SOURCE[account])
        return Event(account, d, kw.pop("t", None) or self._t(), desc, Decimal(amount), direction, channel, category, **kw)

    def _budget(self, category_group: str, factor: float = 1.0) -> float:
        return self.p.monthly_spend * self._targets[category_group] / 100 * factor * self.rng.uniform(0.92, 1.08)

    # ---- generation -----------------------------------------------------------------

    def generate(self, start: date, end: date) -> list[Event]:
        events: list[Event] = []
        y, m = start.year, start.month
        while (y, m) <= (end.year, end.month):
            events.extend(e for e in self._month(y, m) if start <= e.txn_date <= end)
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        events.extend(self._anomalies(events))
        events.sort(key=lambda e: (e.txn_date, e.txn_time or time(0)))
        return events

    def _month(self, y: int, m: int) -> list[Event]:
        p = self.p
        days = _month_days(y, m)
        ramadan_days = sum(1 for d in days if _in(d, RAMADAN)) / len(days)
        pre_eid = any(d - timedelta(days=14) <= x <= d for d in days for x in EID_UL_FITR + EID_UL_ADHA)
        summer, winter = m in (5, 6, 7, 8, 9), m in (12, 1, 2)
        out: list[Event] = []

        out += self._income(y, m, days)
        income = [e for e in out if e.direction == "credit"]
        self._payday = max(income, key=lambda e: e.amount).txn_date if income else None
        out += self._housing(days, summer, winter)
        out += self._fixed(days)

        season = {
            "groceries": 1 + 0.25 * ramadan_days,
            "dining": 1 - 0.2 * ramadan_days,
            "clothing": 2.2 if pre_eid else 0.75,
        }
        for category, group in GROUP_OF.items():
            if category in ("rent", "utilities", "subscriptions"):
                continue
            budget = self._budget(group, season.get(category, 1.0))
            if group == "recreation":
                share_entertainment = 1 - sum(a for _, _, a, _ in p.subscriptions) / max(budget, 1)
                budget = max(budget * share_entertainment, budget * 0.15)
            budget -= sum(float(e.amount) for e in out if e.category == category and e.direction == "debit")
            if category == "education" and p.kind == "student":
                budget *= 0.25  # the rest goes to the two semester fees
            out += self._purchases(category, budget, p.freq.get(category, 2), days, ramadan_days > 0)

        out += self._transfers(days)
        out += self._cash_withdrawals(out, days)
        return out

    # ---- income and fixed flows -------------------------------------------------------

    def _income(self, y: int, m: int, days: list[date]) -> list[Event]:
        p, r = self.p, self.rng
        if p.kind in ("salaried", "family"):
            return [self._ev("bank", days[0], f"SALARY CREDIT {p.employer}", p.monthly_income, "credit", "ibft", "salary",
                             t=time(9, 5), is_recurring=True, payee=p.employer)]
        if p.kind == "student":
            out = [self._ev("wallet", days[0], "Received from ABBU", 25_000, "credit", "wallet", "transfer_in",
                            is_recurring=True, payee="Abdul Ghafoor", **self._note("allowance", "transfer_in"))]
            for _ in range(r.choice([1, 1, 2])):
                d = r.choice(days[5:])
                tutor = r.choice(["KAMRAN ACADEMY", "STAR TUITION CENTRE", "MRS SHAHID"])
                out.append(self._ev("bank", d, f"IBFT FROM {tutor}", self._round(r.uniform(4_000, 9_000), 500), "credit",
                                    "ibft", "income_other", payee=tutor, **self._note("tuition", "income_other")))
            return out
        # freelancer: two to four foreign payouts at irregular dates
        out = []
        n = r.choice([2, 3, 3, 4])
        weights = [r.uniform(0.5, 1.5) for _ in range(n)]
        total = p.monthly_income * r.uniform(0.7, 1.3)
        for w in weights:
            d = r.choice(days)
            source, desc = r.choice([
                ("PAYONEER", "HOME REMITTANCE PAYONEER INC"),
                ("PAYONEER", "IBFT FROM PAYONEER PAKISTAN"),
                ("UPWORK", "INWARD REMITTANCE UPWORK GLOBAL INC"),
                ("FIVERR", "FOREIGN REMITTANCE FIVERR INTL"),
            ])
            out.append(self._ev("bank", d, desc, self._round(total * w / sum(weights), 1), "credit", "ibft",
                                "income_other", payee=source))
        return out

    def _housing(self, days: list[date], summer: bool, winter: bool) -> list[Event]:
        p, r = self.p, self.rng
        housing = p.monthly_spend * self._targets["housing"] / 100
        rent = self._round(housing * p.rent_fraction, 500)
        out = [self._ev("bank", days[2], f"RAAST P2P TO {p.landlord}", rent, "debit", "raast", "rent",
                        is_recurring=True, payee=p.landlord, **self._note(None, "rent"))]
        utilities = housing * (1 - p.rent_fraction)
        electricity = utilities * 0.65 * (1.35 if summer else 0.65 if winter else 0.95) * r.uniform(0.9, 1.1)
        gas = utilities * 0.25 * (2.4 if winter else 0.55) * r.uniform(0.9, 1.1)
        water = utilities * 0.10
        bills = [(BY_NAME[p.disco], electricity, 12), (BY_NAME[p.gas], gas, 14)]
        if p.kind != "student":
            water_board = {"ISB": "CDA Water", "LHR": "WASA Lahore", "KHI": "Water Board"}[p.city]
            bills.append((BY_NAME[water_board], water, 16))
        for merchant, amount, day in bills:
            out.append(self._bill(merchant, self._round(amount, 1), days[min(day, len(days)) - 1]))
        return out

    def _bill(self, merchant: Merchant, amount: Decimal, d: date) -> Event:
        account = "wallet" if self.rng.random() < self.p.pay["wallet"] else "bank"
        desc, payee = describe(self.rng, merchant, "bill", account, self.p)
        return self._ev(account, d, desc, amount, "debit", "bill", merchant.category, is_recurring=True,
                        merchant=merchant.name, payee=payee)

    def _price(self, amount: int, d: date) -> tuple[Decimal, list[str]]:
        """Fixed prices rise once on PRICE_RISE; the first higher payment is tagged."""
        if d < PRICE_RISE:
            return Decimal(amount), []
        tags = ["price_change"] if d < PRICE_RISE + timedelta(days=31) else []
        return (Decimal(amount) * PRICE_RISE_FACTOR).quantize(Decimal(1)), tags

    def _fixed(self, days: list[date]) -> list[Event]:
        p, r = self.p, self.rng
        out: list[Event] = []
        if p.isp:
            amount, tags = self._price(p.isp_bill, days[5])
            bill = self._bill(BY_NAME[p.isp], amount, days[5])
            bill.tags = tags
            out.append(bill)
        for name, descriptor, base, day in p.subscriptions:
            d = days[min(day, len(days)) - 1]
            amount, tags = self._price(base, d)
            out.append(self._ev("bank", d, f"{descriptor} ECOM", f"{amount}.00", "debit", "card", "subscriptions",
                                t=self._t(0, 6), is_recurring=True, merchant=name, payee=descriptor, tags=tags))
        for name, amount, weekday, account in p.weekly:
            merchant = BY_NAME[name]
            channel = {"bank": "card", "wallet": "wallet", "cash": "cash"}[account]
            if name not in self._weekly_text:  # a habit reads the same every week
                desc, payee = describe(r, merchant, channel, account, p)
                self._weekly_text[name] = (merchant.name if account == "cash" else desc, payee)
            desc, payee = self._weekly_text[name]
            for d in (d for d in days if d.weekday() == weekday):
                out.append(self._ev(account, d, desc, amount, "debit", channel, merchant.category, t=self._t(8, 11),
                                    is_recurring=True, merchant=merchant.name, payee=payee))
        edu = p.monthly_spend * self._targets["education"] / 100
        if p.kind == "family":
            school = BY_NAME["Beaconhouse" if p.city != "LHR" else "Lahore Grammar School"]
            desc, payee = describe(r, school, "bill", "bank", p)
            out.append(self._ev("bank", days[9], desc, self._round(edu * 0.8, 50), "debit", "bill", "education",
                                is_recurring=True, merchant=school.name, payee=payee, **self._note(None, "education")))
        if p.kind == "student" and days[0].month in (2, 9):
            uni = BY_NAME["Abasyn University"]
            out.append(self._ev("bank", days[7], "IBFT TO ABASYN UNIVERSITY FEE A/C", self._round(edu * 6 * 0.75, 500),
                                "debit", "ibft", "education", merchant=uni.name, payee="ABASYN UNIVERSITY",
                                **self._note(None, "education")))
        if days[0].month % 3 == 0:
            out.append(self._ev("bank", days[-1], "SMS ALERT CHARGES INCL FED", f"{r.choice([150, 175, 200])}.00", "debit",
                                "other", "fees", t=time(23, 50), merchant="Bank charges", payee=None))
        return out

    # ---- discretionary purchases --------------------------------------------------------

    def _purchases(self, category: str, budget: float, n: int, days: list[date], ramadan: bool) -> list[Event]:
        r, p = self.rng, self.p
        if budget <= 50 or n <= 0 or not self._favourites[category][0]:
            return []
        n = max(1, int(round(n * r.uniform(0.75, 1.25))))
        n = max(1, min(n, int(budget // _FLOOR.get(category, 150))))  # no 40-rupee fuel stops
        weights = [r.lognormvariate(0, p.lumpiness) for _ in range(n)]
        total_w = sum(weights)
        out = []
        for w in weights:
            amount = budget * w / total_w
            merchant = self._pick(category)
            account = r.choices(["bank", "wallet", "cash"], [p.pay["card"], p.pay["wallet"], p.pay["cash"]])[0]
            if account == "cash" and (amount > 6_000 or merchant.online):
                account = "bank"
            channel = {"bank": "card", "wallet": "wallet", "cash": "cash"}[account]
            d = self._day_for(category, days, ramadan)
            value = self._round(amount, 10)
            if channel == "card":
                value = self._paise(value)
            desc, payee = describe(r, merchant, channel, account, p)
            note = self._note(None, category, chance=0.75 if account == "cash" else 0.15)
            hours = (19, 23) if ramadan and category == "dining" else (8, 23)
            out.append(self._ev(account, d, desc, value, "debit", channel, category, t=self._t(*hours),
                                merchant=merchant.name, payee=payee, **note))
        return out

    def _day_for(self, category: str, days: list[date], ramadan: bool) -> date:
        r = self.rng
        weekend = {"dining": 2.0, "clothing": 1.8, "entertainment": 2.5, "groceries": 1.6}.get(category, 1.0)
        weights = [weekend if d.weekday() >= 4 else 1.0 for d in days]
        p = self.p
        if p.weekend_pull != 1.0:
            weights = [w * p.weekend_pull if d.weekday() >= 5 else w for w, d in zip(weights, days)]
        if p.payday_pull and self._payday:
            weights = [w * (1 + p.payday_pull) if 0 <= (d - self._payday).days < 7 else w for w, d in zip(weights, days)]
        if category == "clothing":
            weights = [w * (4 if any(d <= x <= d + timedelta(days=14) for x in EID_UL_FITR + EID_UL_ADHA) else 1)
                       for w, d in zip(weights, days)]
        return r.choices(days, weights)[0]

    def _note(self, kind: str | None, category: str, chance: float = 1.0) -> dict:
        if self.rng.random() > chance:
            return {}
        found = note_for(self.rng, kind or category)
        return {"note": found[0], "note_lang": found[1]} if found else {}

    # ---- transfers, charity and cash ---------------------------------------------------

    def _transfers(self, days: list[date]) -> list[Event]:
        p, r = self.p, self.rng
        out: list[Event] = []
        if p.own_transfer:
            t = self._t(10, 13)
            out.append(self._ev("bank", days[1], f"IBFT TO OWN {p.wallet.upper()} WALLET", p.own_transfer, "debit", "ibft",
                                "transfer_own", t=t, is_recurring=True, payee=p.wallet))
            out.append(self._ev("wallet", days[1], f"Received from own {p.bank} account", p.own_transfer, "credit",
                                "wallet", "transfer_own", t=t, is_recurring=True, payee=p.bank))
        if p.remit_to:
            out.append(self._ev("wallet", days[1], f"Money sent to {p.remit_to}", p.remit, "debit", "wallet", "family",
                                t=self._t(13, 20), is_recurring=True, payee=person_name(r, p.remit_to),
                                **self._note(p.remit_to.lower(), "family")))
        for _ in range(r.choice([0, 1, 1, 2])):  # friends and siblings
            who = person_name(r)
            out.append(self._ev("wallet", r.choice(days), f"Money sent to {who}", self._round(r.uniform(500, 4_000), 100),
                                "debit", "wallet", "family", payee=who, **self._note(None, "family", 0.8)))
        if r.random() < 0.5:
            who = person_name(r)
            out.append(self._ev("wallet", r.choice(days), f"Received from {who}", self._round(r.uniform(500, 3_000), 100),
                                "credit", "wallet", "transfer_in", payee=who, **self._note(None, "transfer_in", 0.6)))
        charity = self._pick("charity")
        desc, payee = describe(r, charity, "wallet", "wallet", p)
        out.append(self._ev("wallet", days[min(24, len(days) - 1)], desc, self._round(r.uniform(300, 2_000), 100), "debit",
                            "wallet", "charity", merchant=charity.name, payee=payee, **self._note(None, "charity", 0.5)))
        for d in days:
            if d in EID_UL_FITR or d in EID_UL_ADHA:
                who = person_name(r)
                out.append(self._ev("wallet", d, f"Money sent to {who}", self._round(r.uniform(2_000, 10_000), 1000),
                                    "debit", "wallet", "family", t=self._t(9, 12), payee=who, **self._note("eidi", "family")))
            ramadan_start = next((a for a, b in RAMADAN if a <= d <= b), None)
            if ramadan_start and d == ramadan_start + timedelta(days=20) and p.kind != "student":
                trust = BY_NAME[r.choice(["Saylani Welfare", "Akhuwat", "The Citizens Foundation", "Edhi Foundation"])]
                out.append(self._ev("bank", d, f"IBFT TO {trust.descriptors[0]}", self._round(p.monthly_income * 0.025, 100),
                                    "debit", "ibft", "charity", merchant=trust.name, payee=trust.descriptors[0],
                                    **self._note("zakat", "charity")))
        return out

    def _cash_withdrawals(self, events: list[Event], days: list[date]) -> list[Event]:
        """ATM withdrawals that roughly fund the month's cash spending, in round notes."""
        cash = sum(float(e.amount) for e in events if e.account == "cash")
        out = []
        while cash > 1_000:
            chunk = min(cash, self.rng.choice([5_000, 10_000, 15_000, 20_000]))
            amount = self._round(chunk, 1000)
            d = self.rng.choice(days)
            out.append(self._ev("bank", d, f"ATM CASH WITHDRAWAL {self.p.area}", amount, "debit", "atm", "cash",
                                t=self._t(9, 21), payee=self.p.area))
            cash -= float(amount)
        return out

    def _anomalies(self, events: list[Event]) -> list[Event]:
        """About 1% injected anomalies of four known types (the `anomaly` field)."""
        r = self.rng
        out: list[Event] = []
        days = sorted({e.txn_date for e in events})
        if not days:
            return out
        per_year = max(1, round(len(days) / 365 * 2))
        card = [e for e in events if e.channel == "card" and e.category in ("dining", "groceries")]
        for e in r.sample(card, k=max(1, len(card) // 120)) if card else []:
            later = time(min(23, e.txn_time.hour), min(59, e.txn_time.minute + r.randint(0, 3))) if e.txn_time else None
            out.append(Event(e.account, e.txn_date, later, e.description, e.amount, "debit", "card", e.category,
                             anomaly="duplicate_charge", merchant=e.merchant, payee=e.payee))
        shops = [("ELECTRO HUB INTL", "household", 68_450), ("GOLD SOUK JEWELLERS", "clothing", 142_000),
                 ("MEGA TECH MOBILES", "household", 89_999), ("ROYAL CARPETS", "household", 54_300)]
        for _ in range(per_year):
            name, category, amount = r.choice(shops)
            out.append(Event("bank", r.choice(days[len(days) // 3 :]), time(r.randint(1, 4), r.randint(0, 59)),
                             f"POS PURCHASE {name}", self._paise(Decimal(amount)), "debit", "card", category,
                             anomaly="large_new_merchant_odd_hour", payee=name))
        known = [e for e in events if e.channel == "card" and e.category in ("groceries", "dining", "clothing")]
        for e in r.sample(known, k=min(len(known), per_year + 1)):
            out.append(Event(e.account, r.choice(days), self._t(10, 21), e.description,
                             self._paise(Decimal(int(e.amount * r.randint(6, 10)))), "debit", "card", e.category,
                             anomaly="large_at_known_merchant", merchant=e.merchant, payee=e.payee))
        for _ in range(per_year):
            desc = r.choice(["AMZN MKTP US*2K4LP0", "PAYPAL *DIGITALSVC", "GOOGLE *TEMPORARY HOLD", "STEAMGAMES.COM 4259"])
            out.append(Event("bank", r.choice(days), time(r.randint(2, 4), r.randint(0, 59)), desc,
                             Decimal(f"{r.randint(900, 4_500)}.{r.randint(0, 99):02d}"), "debit", "card", "other",
                             anomaly="foreign_charge_odd_hour", payee=desc))
        return out
