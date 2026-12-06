"""How a transaction reads: statement descriptions, payee names and user notes.

Variation is the point: the same merchant shows up as `POS PURCHASE IMTIAZ
SUPER MARKET KARACHI`, `IMTIAZ MEGA*KHI TID48213` or `imtiaz` typed by hand,
and notes mix Roman Urdu and English the way people write them.
"""

import random

from pakledger.merchants import Merchant

CITY = {"ISB": ["ISLAMABAD", "ISB", "RAWALPINDI"], "LHR": ["LAHORE", "LHR"], "KHI": ["KARACHI", "KHI"]}

# (note, language) by category or by a special kind (allowance, eidi, ammi, ...)
NOTES: dict[str, list[tuple[str, str]]] = {
    "groceries": [("sabzi aur doodh", "roman_urdu"), ("ghar ka saman", "roman_urdu"), ("atta chawal daal", "roman_urdu"),
                  ("anday aur double roti", "roman_urdu"), ("mahine ka rashan", "roman_urdu"), ("phal fruit", "roman_urdu"),
                  ("gosht", "roman_urdu"), ("weekly groceries", "english"), ("milk and bread", "english"),
                  ("vegetables", "english"), ("ration for the month", "english"), ("eggs, oil, sugar", "english")],
    "dining": [("dosto ke sath khana", "roman_urdu"), ("chai samosay", "roman_urdu"), ("biryani", "roman_urdu"),
               ("raat ka khana bahar", "roman_urdu"), ("iftari", "roman_urdu"), ("canteen lunch", "english"),
               ("dinner with friends", "english"), ("coffee", "english"), ("burger and fries", "english"),
               ("pizza night", "english")],
    "transport": [("petrol dalwaya", "roman_urdu"), ("rickshaw ka kiraya", "roman_urdu"), ("uni tak ride", "roman_urdu"),
                  ("office ride", "english"), ("fuel", "english"), ("bus ticket", "english"), ("car wash", "english"),
                  ("bike ki service", "roman_urdu")],
    "health": [("dawai", "roman_urdu"), ("ammi ki dawai", "roman_urdu"), ("doctor ki fees", "roman_urdu"),
               ("bukhar ki goliyan", "roman_urdu"), ("medicine", "english"), ("blood test", "english"),
               ("dentist", "english")],
    "education": [("bachon ki school fees", "roman_urdu"), ("semester fees", "english"), ("kitabein", "roman_urdu"),
                  ("photocopy notes", "english"), ("tuition fees", "english"), ("course fee", "english"),
                  ("copiyan aur pen", "roman_urdu")],
    "clothing": [("eid ke kapray", "roman_urdu"), ("joote", "roman_urdu"), ("bachon ke kapray", "roman_urdu"),
                 ("silai", "roman_urdu"), ("new shirt", "english"), ("shoes", "english"), ("lawn suit", "english")],
    "household": [("ghar ki cheezain", "roman_urdu"), ("bartan", "roman_urdu"), ("bulb aur tar", "roman_urdu"),
                  ("plumber ko diye", "roman_urdu"), ("kitchen stuff", "english"), ("repair work", "english")],
    "entertainment": [("movie dekhi", "roman_urdu"), ("cricket match ticket", "english"), ("game top up", "english"),
                      ("ghoomne gaye", "roman_urdu")],
    "personal_care": [("baal katwaye", "roman_urdu"), ("parlour", "roman_urdu"), ("kapray dhulwaye", "roman_urdu"),
                      ("haircut", "english"), ("shampoo and soap", "english"), ("phone repair", "english")],
    "mobile_internet": [("balance load", "roman_urdu"), ("package karwaya", "roman_urdu"), ("internet bundle", "english"),
                        ("mobile load", "english")],
    "rent": [("kiraya", "roman_urdu"), ("ghar ka kiraya", "roman_urdu"), ("hostel ka kiraya", "roman_urdu"),
             ("house rent", "english"), ("rent", "english")],
    "family": [("ghar walon ko", "roman_urdu"), ("bhai ko diye", "roman_urdu"), ("behen ki madad", "roman_urdu"),
               ("udhaar wapas", "roman_urdu"), ("for mom", "english"), ("sister's birthday", "english")],
    "charity": [("sadqa", "roman_urdu"), ("khairat", "roman_urdu"), ("masjid ka chanda", "roman_urdu"),
                ("donation", "english"), ("fitrana", "roman_urdu")],
    "transfer_in": [("udhaar wapas mila", "roman_urdu"), ("pizza ka hissa", "roman_urdu"), ("split bill", "english"),
                    ("paid back", "english")],
    "ammi": [("ammi ko", "roman_urdu"), ("ammi ke liye", "roman_urdu"), ("for ammi", "english")],
    "abbu": [("abbu ko", "roman_urdu"), ("ghar ka kharcha", "roman_urdu"), ("for abbu", "english")],
    "nani": [("nani ke liye", "roman_urdu"), ("nani ki dawai ke paise", "roman_urdu")],
    "eidi": [("eidi", "roman_urdu"), ("bachon ki eidi", "roman_urdu"), ("eid gift", "english")],
    "zakat": [("zakat", "roman_urdu"), ("is saal ki zakat", "roman_urdu"), ("zakat payment", "english")],
    "allowance": [("jeb kharch", "roman_urdu"), ("mahine ka kharcha", "roman_urdu"), ("monthly allowance", "english")],
    "tuition": [("tuition parhane ke paise", "roman_urdu"), ("tutoring payment", "english"), ("part time", "english")],
}

FIRST = ["Ali", "Ahmed", "Usman", "Bilal", "Hassan", "Fatima", "Ayesha", "Zainab", "Sana", "Imran", "Kashif", "Hira",
         "Saad", "Mahnoor", "Danish", "Nida", "Faisal", "Rabia", "Asad", "Maryam", "Tariq", "Sadia", "Waqas", "Iqra"]
LAST = ["Khan", "Raza", "Butt", "Qureshi", "Malik", "Sheikh", "Chaudhry", "Abbasi", "Siddiqui", "Hussain", "Javed",
        "Iqbal", "Mirza", "Shah", "Akhtar", "Rehman"]
RELATION_NAMES = {"AMMI": "Shahida Parveen", "ABBU": "Abdul Ghafoor", "NANI": "Zubaida Begum"}


def person_name(rng: random.Random, relation: str | None = None) -> str:
    if relation in RELATION_NAMES:
        return RELATION_NAMES[relation]
    return f"{rng.choice(FIRST)} {rng.choice(LAST)}"


def note_for(rng: random.Random, kind: str) -> tuple[str, str] | None:
    options = NOTES.get(kind)
    return rng.choice(options) if options else None


def _descriptor(rng: random.Random, merchant: Merchant) -> str:
    text = rng.choice(merchant.descriptors)
    if len(text) > 22 and rng.random() < 0.3:  # card networks cut names at about 22 characters
        text = text[:22].rstrip()
    return text


def describe(rng: random.Random, merchant: Merchant, channel: str, account: str, persona) -> tuple[str, str]:
    """(statement or app description, payee name an SMS would show)."""
    d = _descriptor(rng, merchant)
    city = rng.choice(CITY[persona.city])
    digits = str(rng.randint(10_000, 99_999_999))
    if channel == "cash":
        typed = rng.choice([merchant.name, merchant.name.lower(), d.title(), d.lower().split()[0]])
        return typed, merchant.name
    if channel == "bill":
        d = d.removesuffix(" BILL")
        if account == "wallet":
            return rng.choice([f"{merchant.name} bill payment", f"Bill paid {d}", f"{d} bill"]), d
        return rng.choice([f"{d} BILL PAYMENT", f"UBP {d} CONSUMER {digits}", f"1BILL {d}", f"{d} BILL REF {digits}"]), d
    if channel == "wallet":
        if merchant.category == "charity":
            return rng.choice([f"Donation to {d}", f"Paid to {merchant.name}"]), d
        return rng.choice([f"Paid to {d} via QR", f"{merchant.name} payment", f"Till payment {d}", f"Payment to {d}"]), d
    online = merchant.online
    templates = [f"POS PURCHASE {d} {city}", f"POS {d} {city}", f"PURCHASE {d} TID{digits[:6]}", f"{d}*{city}",
                 f"DEBIT CARD TXN {d}"]
    if online:
        templates += [f"{d} ECOM", f"ECOM {d}", f"{d} ONLINE"]
    return rng.choice(templates), d
