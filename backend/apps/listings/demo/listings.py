"""Demo homes. Every photo belongs to exactly one listing.

The homes, prices and people are invented, and the phone numbers are obvious
placeholders. Photo names are the StockSnap IDs listed in photos/CREDITS.md.
"""

# (latitude, longitude) of each neighbourhood, not of any real building.
AREAS = {
    "Ngara, Nairobi": ("-1.2745", "36.8250"),
    "Parklands, Nairobi": ("-1.2620", "36.8180"),
    "Kahawa Sukari, Kiambu": ("-1.1880", "36.9420"),
    "Kahawa Wendani, Kiambu": ("-1.1810", "36.9270"),
    "Juja, Kiambu": ("-1.1020", "37.0150"),
    "Thika, Kiambu": ("-1.0390", "37.0750"),
    "Kilimani, Nairobi": ("-1.2900", "36.7870"),
    "Kileleshwa, Nairobi": ("-1.2800", "36.7780"),
    "Lavington, Nairobi": ("-1.2780", "36.7680"),
    "Westlands, Nairobi": ("-1.2670", "36.8110"),
    "South B, Nairobi": ("-1.3120", "36.8370"),
    "South C, Nairobi": ("-1.3210", "36.8270"),
    "Ngong Road, Nairobi": ("-1.3000", "36.7700"),
    "Ruaka, Kiambu": ("-1.2060", "36.7820"),
    "Syokimau, Machakos": ("-1.3580", "36.9100"),
    "Rongai, Kajiado": ("-1.3960", "36.7550"),
    "Kasarani, Nairobi": ("-1.2205", "36.8960"),
    "Ruiru, Kiambu": ("-1.1480", "36.9680"),
    "Karen, Nairobi": ("-1.3190", "36.7060"),
    "Hurlingham, Nairobi": ("-1.2960", "36.7990"),
    "Donholm, Nairobi": ("-1.2960", "36.8880"),
    "Zimmerman, Nairobi": ("-1.2100", "36.8950"),
}

ALL = {"wifi": True, "water": True, "power": True, "garbage": True}
NO_WIFI = {**ALL, "wifi": False}
BASIC = {"wifi": False, "water": True, "power": True, "garbage": False}


def home(title, kind, area, rent, photos, text, *, campus=None, furnished=True,
         utilities=ALL, deposit=True, badge="verified_poster", days=5):
    return {
        "title": title,
        "kind": kind,
        "area": area,
        "rent": rent,
        "photos": photos.split(),
        "text": text,
        "campus": campus,
        "furnished": furnished,
        "utilities": utilities,
        "deposit": deposit,
        "badge": badge,
        "days": days,
    }


UON, KU = "university-of-nairobi", "kenyatta-university"
JKUAT, MKU = "jkuat", "mount-kenya-university"
STUDENT = "student_verified"

PUBLISHED = [
    # Student housing
    home("Bright study bedsitter in Ngara", "bedsitter", "Ngara, Nairobi", 14500,
         "EGXWIV409M 06OAHLI7B4",
         "A built-in bed and a full-width desk leave plenty of room to study. "
         "Ten minutes on foot to the University of Nairobi. Water runs all week.",
         campus=UON, badge=STUDENT, days=2),
    home("Quiet studio with a reading corner", "studio", "Parklands, Nairobi", 19000,
         "W36Z806O9S OE0F9BHXJQ",
         "Second-floor studio facing the garden side, away from the main road. "
         "The bus to campus stops outside the gate.",
         campus=UON, days=6),
    home("Sunny furnished studio near campus", "studio", "Ngara, Nairobi", 18500,
         "FND1JADL6W LTCQNB2L7A",
         "One large room with a bed, a work table and a small dining corner. "
         "Shared laundry line on the roof.",
         campus=UON, badge=STUDENT, days=9),
    home("Bed in a calm shared room", "shared-room", "Ngara, Nairobi", 8500,
         "8G736CHNLE JRHSFSKQZQ",
         "Share with one other student. Each side has its own shelf, lamp and "
         "lockable cupboard. Rent includes water and Wi-Fi.",
         campus=UON, days=12),
    home("Bedsitter with a proper work desk", "bedsitter", "Kahawa Sukari, Kiambu", 11000,
         "4ALWT6KXM0 HQX25WV16Z",
         "Corner room with two windows, a desk and a reading chair. "
         "Fifteen minutes on foot to Kenyatta University.",
         campus=KU, badge=STUDENT, days=3),
    home("One-bedroom with a shaded balcony", "1-bedroom", "Kahawa Wendani, Kiambu", 17000,
         "9R85GU3I2P AKGBFV2SLU",
         "Fitted wardrobe in the bedroom, and a balcony big enough for a table. "
         "Matatus to KU and town stop at the corner.",
         campus=KU, days=8),
    home("Budget bedsitter, short walk to KU", "bedsitter", "Kahawa Sukari, Kiambu", 8500,
         "12B5400E80 3E40BB7D1D",
         "Simple and clean, with wooden floors and morning light. "
         "Token electricity, so you pay only for what you use.",
         campus=KU, utilities=BASIC, deposit=False, badge="none", days=15),
    home("Two-bedroom flat to share", "2-bedroom", "Kahawa Sukari, Kiambu", 26000,
         "6SMA09U7Y8 XWI13131WH 9G5X445AP9",
         "Ideal for two students splitting the rent. Large living room, one double "
         "and one single bedroom, and a fitted kitchen.",
         campus=KU, badge=STUDENT, days=4),
    home("White-walled studio by the main gate", "studio", "Juja, Kiambu", 12000,
         "GHO1DFAPP7 QXRZLX36A5",
         "Five minutes to the JKUAT main gate. High ceiling, big window, and a "
         "small balcony rail for plants.",
         campus=JKUAT, utilities=NO_WIFI, days=7),
    home("Shared room for two, bicycle parking", "shared-room", "Juja, Kiambu", 6500,
         "NGQ6DC87I0 MWL2LBZHBB",
         "Twin room in a student house with a caretaker on site. "
         "Safe indoor space for bicycles.",
         campus=JKUAT, deposit=False, badge="none", days=18),
    home("One-bedroom with a full kitchen", "1-bedroom", "Juja, Kiambu", 15000,
         "UJCTKDCTXC L07UXRLREE",
         "Good for a couple or two friends. Separate kitchen with a large worktop "
         "and plenty of light.",
         campus=JKUAT, utilities=NO_WIFI, days=10),
    home("Loft-style bedsitter under the roof", "bedsitter", "Juja, Kiambu", 10500,
         "JI2IXX99AR W5XOXG9XI2",
         "Top-floor room with a sloping ceiling. Very quiet, with a separate "
         "reading corner and open shelves.",
         campus=JKUAT, badge=STUDENT, days=13),
    home("Ground-floor bedsitter near MKU", "bedsitter", "Thika, Kiambu", 8000,
         "4SN5S2S0VC 6M49G7YDLK",
         "Step-free entrance and a private bathroom. "
         "Eight minutes on foot to Mount Kenya University.",
         campus=MKU, utilities=BASIC, badge="none", days=20),
    home("Two-bedroom flat with a big sitting room", "2-bedroom", "Thika, Kiambu", 22000,
         "ZZ1IHRDEML C26E1DKA02 D3901L7G93",
         "Popular with final-year students sharing. Borehole water and a backup "
         "tank for dry weeks.",
         campus=MKU, badge=STUDENT, days=5),
    home("Airy corner studio", "studio", "Thika, Kiambu", 11500,
         "XCOZ3XTV7M BOCSDFZZQD",
         "Windows on two sides and polished floors. Close to the market and the "
         "main stage.",
         campus=MKU, utilities=NO_WIFI, days=11),
    # Open to everyone
    home("Furnished one-bedroom with a garden balcony", "1-bedroom", "Kilimani, Nairobi", 68000,
         "WKMVXACB6C XVTMPEYKEE DGBAEIS339 F4CZ0LN5OO QCNTAJYHGG H8SXFODO3W",
         "Move-in ready, with warm wood finishes throughout. The living room and "
         "the bedroom both open onto the balcony. Lift, backup power and covered "
         "parking for one car.",
         days=1),
    home("Two-bedroom with an open living area", "2-bedroom", "Kileleshwa, Nairobi", 95000,
         "HIH67XC5G0 WP7CVEDSVY APBDJIC32G 8JQITZ05LX IOVITFCRP4",
         "Bright fourth-floor apartment with a large kitchen island. Both bedrooms "
         "have their own bathroom. Pool and gym in the building.",
         days=3),
    home("Family maisonette with a double-height lounge", "2-bedroom", "Lavington, Nairobi", 120000,
         "D0NOMANBA7 TDNJ1H4VYN HTE9LOGFC1 KWRZNZ6DC6",
         "Two floors, a fireplace in the main bedroom and a small private garden. "
         "Gated court of eight homes with a guard.",
         days=6),
    home("Brick-wall loft for city living", "1-bedroom", "Westlands, Nairobi", 85000,
         "NF6P1OX124 FY7AZE0Z59 KJMCMT9L2C",
         "Exposed brick, tall windows and a long table that seats eight. "
         "Walk to offices, shops and the weekend market.",
         days=4),
    home("Serviced studio in timber finish", "studio", "Westlands, Nairobi", 55000,
         "ORRHZ1VULX OJLOIYVJ9B SX2H0BU5EG",
         "Compact and calm, with cleaning twice a week. Rent covers power, water "
         "and fast internet.",
         days=8),
    home("Two-bedroom flat with a white kitchen", "2-bedroom", "South B, Nairobi", 45000,
         "QSX4WH8BDB 3ZX53UFU8B BN4W83DV5X",
         "Third-floor flat in a quiet estate. The kitchen opens into the dining "
         "room, and the lounge gets sun until evening.",
         furnished=False, utilities=NO_WIFI, days=9),
    home("One-bedroom with polished floors", "1-bedroom", "South C, Nairobi", 38000,
         "YED8JWCWVB NNZ04PGNFD",
         "Modern block near Mombasa Road, with a lift and a rooftop drying area. "
         "Easy ride to town and to the airport.",
         days=7),
    home("Modern one-bedroom, leafy living room", "1-bedroom", "Ngong Road, Nairobi", 48000,
         "PQBKOX33PD FYCMDNOLYU",
         "Newly finished, with a separate laundry area. Supermarket and matatu "
         "stage two minutes away.",
         days=10),
    home("New apartment with city-size windows", "1-bedroom", "Ruaka, Kiambu", 32000,
         "478BZDEA2Y HDPPQ30LL2",
         "First tenants in a new block. Light oak floors, a balcony and parking "
         "for one car.",
         furnished=False, days=12),
    home("Two-bedroom near the railway station", "2-bedroom", "Syokimau, Machakos", 35000,
         "TQNWBTLHLY 11VBKSE76A 22UZQXPGVU",
         "Take the train to town and skip the traffic. Family estate with a "
         "playground and a borehole.",
         utilities=NO_WIFI, days=14),
    home("Bedsitter with its own entrance", "bedsitter", "Rongai, Kajiado", 9500,
         "IXP2CXMSSC DJFEUF4EV6",
         "Private entrance, tiled kitchen corner and a small sitting area. "
         "Ten minutes to the Rongai stage.",
         utilities=BASIC, badge="none", days=16),
    home("Affordable studio near Thika Road", "studio", "Kasarani, Nairobi", 17500,
         "W9NA327MNL UQOXY4POK8",
         "Concrete-and-wood studio with a shared courtyard. Direct matatus to "
         "town all day.",
         utilities=NO_WIFI, days=17),
    home("Two-bedroom in a gated court", "2-bedroom", "Ruiru, Kiambu", 30000,
         "JHSDTEBZJ6 NCEEGGU7W4 BI5I6XCGGC",
         "Spacious flat in a court of twelve. Children play safely inside the "
         "gate, and the bypass is close.",
         days=19),
]

PENDING = [
    home("Garden cottage with a covered patio", "1-bedroom", "Karen, Nairobi", 60000,
         "69HGCEWOIR 9QLIF5KSSQ WNQWB2KMDH",
         "Detached cottage on a shared compound, with its own patio and a "
         "vegetable patch.", days=1),
    home("Light studio close to the hospital", "studio", "Hurlingham, Nairobi", 36000,
         "87ONRC5PWV X1NQN2EPUV",
         "Popular with medical staff on shifts. Quiet block with day and night "
         "security.", days=1),
    home("Two-bedroom flat with a green sofa", "2-bedroom", "Donholm, Nairobi", 28000,
         "KW8EPCQUQR M235DH8I3H DTZVUDUTRV",
         "Second-floor flat near the shopping centre. The sofa set stays if you "
         "want it.", furnished=False, days=2),
    # Contains a phone number on purpose, so the review screen shows its warning.
    home("Top-floor one-bedroom with a view", "1-bedroom", "Parklands, Nairobi", 42000,
         "BI0P6D3WL9 WCYAWFFVUO",
         "Large lounge with a view over the trees. Call 0700 000 123 to view it "
         "today.", days=0),
]

REJECTED = home(
    "Cheap bedsitter, pay today", "bedsitter", "Zimmerman, Nairobi", 5000,
    "S5GFL81F72 S1ZAC7EE3A",
    "Empty bedsitter at a very low price, available now.",
    furnished=False, days=4, badge="none",
)
REJECTION_REASON = (
    "The photos show a furnished lounge, but the listing describes an empty "
    "bedsitter. Please upload photos of the actual room."
)

DRAFT = home(
    "Studio with a piano corner", "studio", "Kileleshwa, Nairobi", 40000,
    "41AG8AS7OG D3OTBIDS9X",
    "Draft: still waiting for photos of the bathroom.", days=0,
)
