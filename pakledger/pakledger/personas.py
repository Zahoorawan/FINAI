"""The four synthetic people PakLedger generates.

Amounts are monthly PKR at 2026 prices. `tilt` multiplies the national HIES
group shares (see calibration.py); `pay` is how discretionary spending is paid
(card from the bank account, mobile wallet, or cash).
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Persona:
    key: str
    name: str
    kind: str  # student, salaried, family, freelancer
    city: str  # ISB, LHR or KHI, matching merchant city codes
    area: str  # shown on ATM and POS lines
    monthly_income: int
    monthly_spend: int  # consumption budget the HIES shares are applied to
    tilt: dict[str, float]
    pay: dict[str, float]
    employer: str = ""
    bank: str = "HBL"
    bank_last4: str = "4821"
    wallet: str = "JazzCash"
    wallet_last4: str = "7710"
    rent_fraction: float = 0.6  # part of the housing budget that is rent
    landlord: str = ""
    disco: str = "IESCO"
    gas: str = "SNGPL"
    isp: str | None = None
    isp_bill: int = 0
    subscriptions: tuple[tuple[str, str, int, int], ...] = ()  # merchant, descriptor, amount, day
    own_transfer: int = 0  # bank to own wallet each month
    remit_to: str | None = None
    remit: int = 0
    freq: dict[str, int] = field(default_factory=dict)  # discretionary purchases per month
    weekly: tuple[tuple[str, int, int, str], ...] = ()  # merchant, amount, weekday (0 = Monday), account
    # Spending habits, varied to make the money-personality training population. The defaults are
    # the four personas' own habits and leave their generated ledgers unchanged.
    weekend_pull: float = 1.0  # extra weight on Saturday and Sunday for everyday purchases
    payday_pull: float = 0.0  # extra weight on the seven days from the month's biggest income
    lumpiness: float = 0.6  # spread of purchase sizes in a month (lognormal sigma): higher is burstier


SALARIED = Persona(
    key="salaried",
    name="Test User",
    kind="salaried",
    city="ISB",
    area="F-10 MARKAZ",
    monthly_income=185_000,
    monthly_spend=118_000,
    tilt={"food": 0.6, "restaurants": 2.0, "housing": 1.1, "transport": 1.5, "recreation": 4.0,
          "communication": 1.2, "education": 0.3, "furnishings": 0.8, "misc": 0.8},
    pay={"card": 0.6, "wallet": 0.25, "cash": 0.15},
    employer="NETSOL TECHNOLOGIES",
    rent_fraction=0.72,
    landlord="MALIK RIAZ",
    isp="Nayatel",
    isp_bill=3_499,
    subscriptions=(("Netflix", "NETFLIX.COM", 1_100, 18), ("Spotify", "SPOTIFY PK", 299, 22)),
    own_transfer=30_000,
    remit_to="AMMI",
    remit=15_000,
    weekly=(("Kausar Dairy", 1_500, 6, "cash"),),
    freq={"groceries": 14, "dining": 12, "transport": 16, "health": 2, "clothing": 2, "household": 1,
          "entertainment": 2, "personal_care": 2, "mobile_internet": 3, "education": 1},
)

STUDENT = Persona(
    key="student",
    name="Hamza Afridi",
    kind="student",
    city="ISB",
    area="H-8",
    monthly_income=34_000,
    monthly_spend=30_000,
    tilt={"food": 0.45, "restaurants": 3.0, "housing": 0.8, "transport": 1.4, "education": 3.0,
          "communication": 2.0, "recreation": 3.0, "health": 0.6, "furnishings": 0.2, "misc": 0.6},
    pay={"card": 0.1, "wallet": 0.55, "cash": 0.35},
    bank="Meezan Bank",
    bank_last4="3307",
    wallet="JazzCash",
    wallet_last4="5512",
    rent_fraction=0.85,
    landlord="AL NOOR BOYS HOSTEL",
    disco="IESCO",
    gas="SNGPL",
    subscriptions=(("Spotify", "SPOTIFY PK", 299, 9),),
    weekly=(("Metro Bus", 500, 0, "wallet"),),
    freq={"groceries": 8, "dining": 22, "transport": 18, "health": 1, "clothing": 1, "household": 1,
          "entertainment": 2, "personal_care": 2, "mobile_internet": 4, "education": 2},
)

FAMILY = Persona(
    key="family",
    name="Rashid Mehmood",
    kind="family",
    city="LHR",
    area="JOHAR TOWN",
    monthly_income=145_000,
    monthly_spend=128_000,
    tilt={"education": 3.5, "restaurants": 0.7, "recreation": 0.8},
    pay={"card": 0.35, "wallet": 0.15, "cash": 0.5},
    employer="PACKAGES LIMITED",
    bank="UBL",
    bank_last4="6094",
    wallet="Easypaisa",
    wallet_last4="2268",
    rent_fraction=0.55,
    landlord="CH NADEEM AKHTAR",
    disco="LESCO",
    gas="SNGPL",
    isp="PTCL",
    isp_bill=2_999,
    subscriptions=(("YouTube Premium", "GOOGLE YOUTUBE", 479, 14),),
    own_transfer=15_000,
    remit_to="NANI",
    remit=5_000,
    weekly=(("Gujjar Milk Shop", 2_100, 6, "cash"),),
    freq={"groceries": 20, "dining": 5, "transport": 10, "health": 3, "clothing": 3, "household": 2,
          "entertainment": 1, "personal_care": 3, "mobile_internet": 4, "education": 2},
)

FREELANCER = Persona(
    key="freelancer",
    name="Sana Qureshi",
    kind="freelancer",
    city="KHI",
    area="GULSHAN",
    monthly_income=260_000,
    monthly_spend=125_000,
    tilt={"food": 0.7, "restaurants": 1.8, "communication": 2.0, "recreation": 6.5, "transport": 1.2,
          "education": 0.6},
    pay={"card": 0.5, "wallet": 0.35, "cash": 0.15},
    bank="MCB",
    bank_last4="1458",
    wallet="SadaPay",
    wallet_last4="9031",
    rent_fraction=0.65,
    landlord="SYED FAISAL ALI",
    disco="K-Electric",
    gas="SSGC",
    isp="StormFiber",
    isp_bill=4_200,
    subscriptions=(("ChatGPT", "OPENAI *CHATGPT SUBSCR", 5_650, 3), ("Canva", "CANVA PRO", 2_100, 11)),
    own_transfer=40_000,
    remit_to="ABBU",
    remit=25_000,
    weekly=(("Fresh Basket", 3_500, 5, "wallet"),),
    freq={"groceries": 12, "dining": 14, "transport": 14, "health": 2, "clothing": 2, "household": 1,
          "entertainment": 2, "personal_care": 2, "mobile_internet": 2, "education": 1},
)

PERSONAS: dict[str, Persona] = {p.key: p for p in (STUDENT, SALARIED, FAMILY, FREELANCER)}
DEFAULT_PERSONA = SALARIED
