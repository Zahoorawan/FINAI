"""The PakLedger merchant pool: about 300 Pakistani merchants by category.

Each line is `Name | descriptor spellings | cities`. Descriptors are how the
merchant shows up in statements and SMS (upper case, shortened, misspelt);
the generator picks one and adds terminal codes and city names around it.
Cities: ISB (Islamabad and Rawalpindi), LHR, KHI; empty means nationwide or online.

Relation to the backend: `finai.reference_data.MERCHANTS` is FinAI's own
directory of well-known merchants (its alias table). Many chains here are in
that directory too, under the same canonical name and the same category; a
backend test checks that every shared name agrees. The long tail of local
shops (kiryana stores, karahi houses, medical stores) is only here: FinAI has
to categorise those from the text, which is what the trained model is for.
"""

from dataclasses import dataclass

_POOL = {
    "groceries": """
Imtiaz Super Market | IMTIAZ SUPER MARKET; IMTIAZ MEGA; IMTIAZ STORE |
Carrefour | CARREFOUR; CARREFOUR CENTAURUS; CARREFOUR PACKAGES MALL |
Al-Fatah | AL-FATAH; AL FATAH STORE; ALFATAH | LHR ISB
Metro Cash & Carry | METRO CASH & CARRY; METRO C&C; METRO PAKISTAN |
Chase Up | CHASE UP; CHASEUP SUPERSTORE | KHI
Naheed Supermarket | NAHEED SUPERMARKET; NAHEED | KHI
Green Valley | GREEN VALLEY F-10; GREEN VALLEY HYPERMART | ISB
Esajee's | ESAJEES; ESAJEE'S F-6 | ISB
Jalal Sons | JALAL SONS; JALALSONS DHA | LHR
Utility Stores | UTILITY STORES CORP; USC STORE |
Daraz Mart | DARAZ MART |
Pandamart | PANDAMART; PANDAMART ORDER |
Hyperstar | HYPERSTAR; HYPERSTAR FORTRESS | LHR KHI
Euro Store | EURO STORE; EUROSTORE | KHI
Save Mart | SAVE MART; SAVEMART | ISB
Hamza Mart | HAMZA MART | ISB
Rahim Store | RAHIM STORE; RAHIM STORE CLIFTON | KHI
Spar | SPAR SUPERMARKET; SPAR PAKISTAN | KHI
Bin Hashim Pharmacy and Mart | BIN HASHIM MART | KHI
Shaheen Chemist and Store | SHAHEEN STORE | ISB
Grocer App | GROCERAPP; GROCER APP |
Krave Mart | KRAVE MART; KRAVEMART |
Airlift Express | AIRLIFT EXPRESS |
Bashir Kiryana Store | BASHIR KIRYANA; BASHIR KIRYANA STORE | ISB
Madina Cash and Carry | MADINA CASH N CARRY; MADINA C&C | LHR
Al Rehman Karyana | AL REHMAN KARYANA; ALREHMAN STORE | LHR
Faisal General Store | FAISAL GENERAL STORE | KHI
New Punjab Kiryana | NEW PUNJAB KIRYANA | ISB
Bismillah Departmental Store | BISMILLAH DEPT STORE; BISMILLAH STORE | LHR
Gourmet Bakery | GOURMET BAKERS; GOURMET FOODS | LHR ISB
Shezan Bakers | SHEZAN BAKERS | LHR
Rehmat-e-Shereen | REHMAT E SHEREEN; REHMAT SHEREEN | KHI
Nirala Sweets | NIRALA SWEETS | LHR ISB
Hafiz Sweets | HAFIZ SWEETS | ISB
Kausar Dairy | KAUSAR DAIRY; KAUSAR MILK SHOP | ISB
Gujjar Milk Shop | GUJJAR MILK SHOP; GUJJAR DAIRY | LHR
Prime Dairy | PRIME DAIRY; PRIMEDAIRY | KHI
Haji Fruit Shop | HAJI FRUIT SHOP; HAJI FRUITS | ISB
Sabzi Mandi Stall 14 | SABZI MANDI; MANDI STALL | LHR
Fresh Basket | FRESH BASKET; FRESHBASKET | KHI
Ghulam Rasool Atta Chakki | ATTA CHAKKI; GHULAM RASOOL CHAKKI | LHR
Butt Meat Shop | BUTT MEAT SHOP; BUTT GOSHT | LHR
Al Kabir Meat | AL KABIR MEAT; ALKABIR | KHI
K&N's | K&NS; K AND N; KNS OUTLET |
Sufi Chicken Shop | SUFI CHICKEN; SUFI POULTRY | ISB
Unique Hypermarket | UNIQUE HYPERMART | KHI
""",
    "dining": """
foodpanda | FOODPANDA; FOODPANDA ORDER; FOOD PANDA PK |
Cheetay | CHEETAY; CHEETAY LOGISTICS |
KFC | KFC; KFC F-7; KFC DHA |
McDonald's | MCDONALDS; MC DONALDS; MCDONALD'S |
Savour Foods | SAVOUR FOODS; SAVOUR BLUE AREA | ISB
Hardee's | HARDEES; HARDEE'S |
Domino's | DOMINOS PIZZA; DOMINO'S |
Pizza Hut | PIZZA HUT; PIZZAHUT |
Gloria Jean's | GLORIA JEANS; GLORIA JEAN'S COFFEES |
Butlers Chocolate Cafe | BUTLERS CHOCOLATE CAFE; BUTLERS | LHR ISB
Tehzeeb Bakers | TEHZEEB BAKERS; TEHZEEB | ISB
Kababjees | KABABJEES; KABABJEES FRIED CHICKEN | KHI ISB
Monal | MONAL; THE MONAL; MONAL MARGALLA | ISB LHR
Burger Lab | BURGER LAB; BURGERLAB |
Johnny & Jugnu | JOHNNY & JUGNU; JOHNNY AND JUGNU | LHR ISB
Howdy | HOWDY; HOWDY BURGERS | LHR
Optp | OPTP; ONE POTATO TWO POTATO |
Cafe Aylanto | CAFE AYLANTO; AYLANTO | LHR
Ginsoy | GINSOY; GINSOY EXTREME | KHI LHR
Ranchers | RANCHERS; RANCHERS CAFE |
Bundu Khan | BUNDU KHAN; BUNDUKHAN | LHR KHI
Student Biryani | STUDENT BIRYANI | KHI
Haji Sahab Biryani | HAJI SAHAB BIRYANI | ISB
Butt Karahi | BUTT KARAHI; BUTT KARAHI TIKKA | LHR
Namak Mandi Tikka House | NAMAK MANDI TIKKA; NAMAK MANDI | ISB
Charsi Tikka | CHARSI TIKKA; CHARSI TIKKA HOUSE | ISB
Habibi Restaurant | HABIBI RESTAURANT; HABIBI | ISB
Kolachi | KOLACHI; KOLACHI RESTAURANT | KHI
Bar BQ Tonight | BAR B Q TONIGHT; BBQ TONIGHT | KHI ISB
Salt'n Pepper | SALT N PEPPER; SALT'N PEPPER VILLAGE | LHR
Jalal Sons Cafe | JALAL CAFE | LHR
Second Cup | SECOND CUP |
Espresso | ESPRESSO CAFE; ESPRESSO DHA | LHR KHI
Chaaye Khana | CHAAYE KHANA; CHAYE KHANA | ISB LHR
Tea Lounge F-6 | TEA LOUNGE; TEALOUNGE | ISB
Dhaba 24 | DHABA 24; DHABA | ISB
Chai Wala Corner | CHAI WALA; CHAIWALA CORNER | LHR
Bunu Khan Daal Chawal | DAAL CHAWAL CORNER | KHI
Hot N Spicy | HOT N SPICY; HOT AND SPICY | KHI
Subway | SUBWAY; SUBWAY PK |
Nando's | NANDOS; NANDO'S |
Fri-Chicks | FRI CHICKS; FRICHICKS |
Jade Cafe | JADE CAFE | ISB
Street 1 Cafe | STREET 1 CAFE | ISB
Mei Kong | MEI KONG | KHI LHR
Tandoor Grill | TANDOOR GRILL | ISB
Peshawari Chappal Kabab | CHAPPAL KABAB; PESHAWARI CHAPPAL | ISB
Lahori Nihari | LAHORI NIHARI; NIHARI HOUSE | LHR
Waris Nihari | WARIS NIHARI | KHI
Cinnabon | CINNABON |
Dunkin | DUNKIN DONUTS; DUNKIN |
Mr Cod | MR COD; MR. COD | LHR ISB
14th Street Pizza | 14TH STREET PIZZA; 14 STREET PIZZA |
Ammu Juice Corner | AMMU JUICE; JUICE CORNER | KHI
University Canteen | UNI CANTEEN; CAFETERIA BLOCK B | ISB
""",
    "utilities": """
K-Electric | K-ELECTRIC; K ELECTRIC BILL; KESC | KHI
LESCO | LESCO; LESCO BILL | LHR
IESCO | IESCO; IESCO BILL; IESCO ELECTRICITY | ISB
PESCO | PESCO; PESCO BILL |
MEPCO | MEPCO; MEPCO BILL |
FESCO | FESCO; FESCO BILL |
GEPCO | GEPCO; GEPCO BILL |
HESCO | HESCO; HESCO BILL |
QESCO | QESCO; QESCO BILL |
SNGPL | SNGPL; SNGPL GAS BILL; SUI NORTHERN | ISB LHR
SSGC | SSGC; SSGC GAS BILL; SUI SOUTHERN | KHI
Water Board | KWSC; KW&SC WATER BILL | KHI
WASA Lahore | WASA; WASA LAHORE | LHR
CDA Water | CDA WATER BILL; CDA | ISB
Lahore Waste Management | LWMC; LWMC FEE | LHR
LPG Cylinder Shop | LPG GAS CYLINDER; LPG REFILL |
Solar Panel Service | SOLAR CLEANING; SOLAR SERVICE |
""",
    "mobile_internet": """
Jazz | JAZZ LOAD; JAZZ RECHARGE; JAZZ POSTPAID; MOBILINK |
Zong | ZONG; ZONG RECHARGE; ZONG 4G |
Telenor | TELENOR; TELENOR LOAD |
Ufone | UFONE; UFONE LOAD |
PTCL | PTCL; PTCL BILL; FLASH FIBER |
Nayatel | NAYATEL; NAYATEL INTERNET BILL | ISB
StormFiber | STORMFIBER; STORM FIBER; CYBERNET | KHI LHR
Wateen | WATEEN; WATEEN TELECOM |
Fiberlink | FIBERLINK; FIBER LINK | LHR
Connect Communications | CONNECT INTERNET | ISB
Jazz Super 4G | JAZZ DEVICE; SUPER 4G |
Onic | ONIC; ONIC SIM |
""",
    "transport": """
PSO | PSO; PSO FUEL STATION; PAKISTAN STATE OIL |
Shell | SHELL; SHELL PETROL PUMP; SHELL SELECT |
Total Parco | TOTAL PARCO; TOTALPARCO |
Attock Petroleum | ATTOCK PETROLEUM; APL FUEL |
Hascol | HASCOL; HASCOL PETROL |
Go Petroleum | GO PETROLEUM; GO PUMP |
Careem | CAREEM; CAREEM RIDE; CAREEM HALA |
Uber | UBER; UBER TRIP |
inDrive | INDRIVE; INDRIVER |
Bykea | BYKEA; BYKEA RIDE |
Yango | YANGO; YANGO RIDE |
Daewoo Express | DAEWOO EXPRESS; DAEWOO |
Faisal Movers | FAISAL MOVERS |
Skyways | SKYWAYS BUS |
M-Tag | M-TAG; MTAG; NHA TOLL |
Metro Bus | METRO BUS CARD; METROBUS | LHR ISB
Orange Line | ORANGE LINE METRO | LHR
Green Line BRT | GREEN LINE BRT; BRT KARACHI | KHI
Pakistan Railways | PAK RAILWAYS; PAKISTAN RAILWAYS |
PIA | PIA; PIACL TICKET |
Airblue | AIRBLUE |
SereneAir | SERENE AIR; SERENEAIR |
Bookme | BOOKME.PK; BOOKME |
Toyota Islamabad Service | TOYOTA ISB SERVICE | ISB
Honda Service Centre | HONDA SERVICE; HONDA 3S |
Atlas Honda Bike Workshop | BIKE WORKSHOP; ATLAS HONDA |
Ali Auto Workshop | ALI AUTOS; ALI AUTO WORKSHOP | LHR
Excise and Taxation | EXCISE TAX; TOKEN TAX |
Rickshaw fare | RICKSHAW; RIKSHAW |
Parking Centaurus | PARKING; CENTAURUS PARKING | ISB
""",
    "health": """
Shaukat Khanum | SHAUKAT KHANUM; SKMCH |
Aga Khan Hospital | AGA KHAN UNIVERSITY HOSPITAL; AKUH | KHI
Chughtai Lab | CHUGHTAI LAB; CHUGHTAI LABS |
Excel Labs | EXCEL LABS; EXCEL LAB | ISB
D. Watson | D WATSON; D. WATSON; DWATSON F-10 | ISB
Fazal Din's Pharma Plus | FAZAL DIN PHARMA; PHARMA PLUS | LHR
Servaid | SERVAID; SERVAID PHARMACY | LHR
Dawaai | DAWAAI; DAWAAI.PK |
Sehat Kahani | SEHAT KAHANI |
Shifa International | SHIFA INTERNATIONAL; SHIFA HOSPITAL | ISB
Maroof International | MAROOF HOSPITAL | ISB
Doctors Hospital | DOCTORS HOSPITAL | LHR
Hameed Latif Hospital | HAMEED LATIF | LHR
South City Hospital | SOUTH CITY HOSPITAL | KHI
Liaquat National | LIAQUAT NATIONAL HOSPITAL; LNH | KHI
Essa Lab | ESSA LAB; ESSA LABORATORY | KHI
IDC | IDC LAB; ISLAMABAD DIAGNOSTIC | ISB
Marham | MARHAM; MARHAM.PK |
Oladoc | OLADOC |
Clinix Pharmacy | CLINIX; CLINIX PHARMACY | LHR
Green Plus Pharmacy | GREEN PLUS; GREENPLUS | ISB
Al Shifa Medical Store | AL SHIFA MEDICAL; ALSHIFA MEDICOS |
Ali Medical Store | ALI MEDICAL STORE; ALI MEDICOS | LHR
Rehman Medical Hall | REHMAN MEDICAL HALL | ISB
City Dental Clinic | CITY DENTAL; DENTAL CLINIC |
Dr Asif Clinic | DR ASIF CLINIC; DR. ASIF | ISB
Al Noor Eye Hospital | AL NOOR EYE; EYE HOSPITAL | LHR
Getz Pharma Store | GETZ PHARMACY |
Mediq Pharmacy | MEDIQ; MEDIQ PHARMACY | KHI
Optical Express | OPTICAL EXPRESS; OPTICIAN |
""",
    "education": """
Abasyn University | ABASYN UNIVERSITY; ABASYN UNI FEE | ISB
Beaconhouse | BEACONHOUSE; BSS FEE |
The City School | THE CITY SCHOOL; CITY SCHOOL FEE |
Coursera | COURSERA; COURSERA.ORG |
Udemy | UDEMY; UDEMY.COM |
LUMS | LUMS; LUMS FEE | LHR
NUST | NUST; NUST FEE | ISB
FAST NUCES | FAST NUCES; FAST UNIVERSITY |
COMSATS | COMSATS; CUI FEE | ISB
Punjab University | PUNJAB UNIVERSITY; PU FEE | LHR
Roots Millennium | ROOTS MILLENNIUM; ROOTS SCHOOL |
Lahore Grammar School | LGS; LAHORE GRAMMAR | LHR
Dar-e-Arqam | DAR E ARQAM; DAR-E-ARQAM SCHOOL |
Allied School | ALLIED SCHOOL |
The Educators | THE EDUCATORS; EDUCATORS SCHOOL |
KIPS Academy | KIPS ACADEMY; KIPS | LHR
Star Academy Tuition | STAR ACADEMY; STAR TUITION |
Saeed Book Bank | SAEED BOOK BANK | ISB
Liberty Books | LIBERTY BOOKS | KHI LHR
Readings | READINGS BOOKSTORE; READINGS | LHR
Paramount Books | PARAMOUNT BOOKS | KHI
Mr Book | MR BOOK; MR. BOOKS | ISB
HEC | HEC; HEC FEE |
Board of Intermediate | BISE FEE; BOARD FEE |
Stationery Mart | STATIONERY; STATIONERS |
""",
    "clothing": """
Daraz | DARAZ.PK; DARAZ; DARAZ ECOM |
Khaadi | KHAADI; KHAADI ONLINE |
Gul Ahmed | GUL AHMED; IDEAS GUL AHMED |
Sapphire | SAPPHIRE; SAPPHIRE RETAIL |
J. | J. JUNAID JAMSHED; JUNAID JAMSHED; J DOT |
Outfitters | OUTFITTERS; OUTFITTERS STORES |
Bata | BATA; BATA PAKISTAN |
Servis | SERVIS; SERVIS SHOES |
Limelight | LIMELIGHT; LIME LIGHT |
Alkaram Studio | ALKARAM; ALKARAM STUDIO |
Nishat Linen | NISHAT LINEN; NISHAT |
Bonanza Satrangi | BONANZA SATRANGI; BONANZA |
Breakout | BREAKOUT; BREAK OUT |
Engine | ENGINE; ENGINE STORE |
Cougar | COUGAR; COUGAR CLOTHING |
Charcoal | CHARCOAL; CHARCOAL STORE |
Diners | DINERS; DINERS CLOTHING |
Edenrobe | EDENROBE; EDEN ROBE |
Stylo | STYLO; STYLO SHOES |
Borjan | BORJAN; BORJAN SHOES |
Hush Puppies | HUSH PUPPIES |
Ndure | NDURE; N DURE |
Generation | GENERATION; GENERATION STORE |
Maria B | MARIA B; MARIA.B |
Agha Noor | AGHA NOOR | LHR
Beechtree | BEECHTREE; BEECH TREE |
Zeen | ZEEN; ZEEN WOMAN |
Uniworth | UNIWORTH |
Bareeze | BAREEZE |
Liberty Market Cloth House | LIBERTY CLOTH HOUSE | LHR
Raja Bazaar Kapra Shop | RAJA BAZAAR CLOTH; KAPRA SHOP | ISB
Tariq Road Shoe Center | TARIQ ROAD SHOES | KHI
Zainab Market Stall | ZAINAB MARKET | KHI
Haroon Tailors | HAROON TAILORS; TAILOR | ISB
Master Tailors | MASTER TAILORS | LHR
""",
    "household": """
Interwood | INTERWOOD; INTERWOOD MOBEL |
Dawlance | DAWLANCE |
Homeshopping.pk | HOMESHOPPING.PK; HOMESHOPPING |
Haier Pakistan | HAIER; HAIER PAKISTAN |
Orient Electronics | ORIENT ELECTRONICS; ORIENT |
PEL | PEL; PAK ELEKTRON |
Gree | GREE AC; GREE |
Habitt | HABITT; HABITT FURNITURE |
Chen One | CHEN ONE; CHENONE |
Shaheen Crockery | SHAHEEN CROCKERY | ISB
Hafeez Centre Electronics | HAFEEZ CENTRE; HAFEEZ CENTER | LHR
Saddar Electronics Market | SADDAR ELECTRONICS | KHI
Ace Hardware Store | HARDWARE STORE; ACE HARDWARE |
Sheikh Plumbing Works | PLUMBER; PLUMBING WORKS |
Ustad Electrician | ELECTRICIAN; BIJLI WALA |
Clean Pro Services | CLEANING SERVICE; CLEAN PRO |
Mrs Kitchenware | KITCHENWARE; MRS KITCHEN |
Molty Foam | MOLTY FOAM; MOLTYFOAM |
Master Celeste | MASTER CELESTE; MASTER FOAM |
Tile Gallery | TILE GALLERY |
Paint House | PAINT HOUSE; BERGER PAINTS |
Mart Kitchen Gas Repair | STOVE REPAIR |
""",
    "entertainment": """
Cinepax | CINEPAX; CINEPAX GIGA MALL |
Nueplex | NUEPLEX; NUEPLEX CINEMAS | KHI
Universal Cinemas | UNIVERSAL CINEMAS | LHR
Super Cinema | SUPER CINEMA | LHR
Centaurus Cineplex | CENTAURUS CINEPLEX | ISB
Joyland | JOYLAND; JOY LAND | LHR
Sindbad | SINDBAD; SINDBAD FUN | KHI
Lake View Park | LAKE VIEW PARK | ISB
Bowling Arena | BOWLING ARENA; XTREME BOWLING |
PSL Tickets | PSL TICKETS; TICKETS PK |
Steam Games | STEAMPOWERED; STEAM GAMES |
PUBG UC Topup | PUBG UC; MIDASBUY |
Daman-e-Koh | DAMAN E KOH | ISB
Book Fair Stall | BOOK FAIR |
""",
    "subscriptions": """
Netflix | NETFLIX; NETFLIX.COM |
Spotify | SPOTIFY; SPOTIFY PK; SPOTIFY P1 |
YouTube Premium | YOUTUBE PREMIUM; GOOGLE YOUTUBE |
Amazon Prime Video | PRIME VIDEO; AMAZON PRIME |
Tapmad | TAPMAD; TAPMAD TV |
Google Play | GOOGLE PLAY; GOOGLE *PLAY |
Apple | APPLE.COM/BILL; ITUNES |
ChatGPT | OPENAI; CHATGPT SUBSCRIPTION |
Canva | CANVA; CANVA PRO |
Microsoft 365 | MICROSOFT 365; MSFT *365 |
Adobe | ADOBE; ADOBE CREATIVE CLOUD |
Grammarly | GRAMMARLY |
Google One | GOOGLE ONE; GOOGLE STORAGE |
Disney Plus Hotstar | HOTSTAR; DISNEY HOTSTAR |
Shahid | SHAHID; SHAHID VIP |
iCloud | ICLOUD; APPLE ICLOUD |
Gym membership Shapes | SHAPES GYM; SHAPES | LHR ISB
Fitness Lab | FITNESS LAB; GYM FEE |
""",
    "personal_care": """
Toni & Guy | TONI&GUY; TONI & GUY |
Saeed Ghani | SAEED GHANI |
Nabila Salon | NABILA SALON; NABILA |
Sabs Salon | SABS SALON | LHR ISB
Hair Cut Barber Shop | BARBER SHOP; HAJJAM; HAIR CUT |
Kaneez Fatima Beauty Parlour | BEAUTY PARLOUR; KANEEZ PARLOUR |
Medora | MEDORA; MEDORA COSMETICS |
Conatural | CONATURAL; CO NATURAL |
Hemani | HEMANI; WB HEMANI |
J. Fragrances | J FRAGRANCES; J. PERFUME |
Rivaj UK | RIVAJ; RIVAJ UK |
Luscious Cosmetics | LUSCIOUS COSMETICS; LUSCIOUS |
Mobile Repair Shop | MOBILE REPAIR; PHONE REPAIR |
Dry Cleaners | DRY CLEAN; DRY CLEANERS; DHOBI |
Laundry Pro | LAUNDRY PRO; LAUNDRY |
""",
    "charity": """
Edhi Foundation | EDHI FOUNDATION; EDHI |
Saylani Welfare | SAYLANI WELFARE TRUST; SAYLANI |
Akhuwat | AKHUWAT; AKHUWAT FOUNDATION |
Shaukat Khanum Donation | SKMCH DONATION |
The Citizens Foundation | TCF; THE CITIZENS FOUNDATION |
Indus Hospital Donation | INDUS HOSPITAL DONATION; INDUS HEALTH |
Alkhidmat Foundation | ALKHIDMAT; AL KHIDMAT FOUNDATION |
Chhipa Welfare | CHHIPA WELFARE; CHHIPA |
JDC Foundation | JDC FOUNDATION; JDC WELFARE |
Masjid Committee | MASJID COMMITTEE; MASJID FUND |
Rizq | RIZQ; RIZQ FOOD BANK |
""",
    "fees": """
Bank charges | SMS CHARGES; SERVICE CHARGES; ANNUAL FEE; FED ON CHARGES; WHT |
Debit card fee | DEBIT CARD ANNUAL FEE; CARD ISSUANCE FEE |
""",
}


# Billers: paid by monthly bill only, never picked for an ordinary purchase.
BILLERS = {"PTCL", "Nayatel", "StormFiber", "Wateen", "Fiberlink", "Connect Communications"}

# Paid only by card or wallet, never in cash.
ONLINE = {
    "Daraz Mart", "Pandamart", "Grocer App", "Krave Mart", "Airlift Express", "foodpanda", "Cheetay", "Bookme",
    "Dawaai", "Sehat Kahani", "Marham", "Oladoc", "Coursera", "Udemy", "Daraz", "Homeshopping.pk", "Steam Games",
    "PUBG UC Topup", "PSL Tickets", "Uber", "Yango", "Onic",
}


@dataclass(frozen=True)
class Merchant:
    name: str
    category: str
    descriptors: tuple[str, ...]
    cities: tuple[str, ...]  # empty: nationwide or online

    @property
    def online(self) -> bool:
        return self.name in ONLINE or self.category == "subscriptions"

    def serves(self, city: str) -> bool:
        return not self.cities or city in self.cities


def _parse() -> list[Merchant]:
    out: list[Merchant] = []
    for category, block in _POOL.items():
        for line in block.strip().splitlines():
            name, descriptors, cities = (part.strip() for part in line.split("|"))
            out.append(Merchant(name, category, tuple(d.strip() for d in descriptors.split(";")), tuple(cities.split())))
    return out


MERCHANTS: list[Merchant] = _parse()
BY_NAME: dict[str, Merchant] = {m.name: m for m in MERCHANTS}


def in_category(category: str, city: str) -> list[Merchant]:
    return [m for m in MERCHANTS if m.category == category and m.serves(city)]
