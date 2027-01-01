"""A hotel ballroom in the afternoon. A recipient can only receive later. Everything here is synthetic."""

from app.fixtures.parts import POLICY as POLICY
from app.fixtures.parts import STAFF, at, lot, need, route, slot

LABEL = "AFTERSHOW / Hotel Ballroom Rescue (synthetic demo)"
START = at("15:00")
DEADLINE = at("19:00")
GATES = [{"code": "G1", "opens_at": at("15:30"), "closes_at": at("18:45"), "capacity": 1}]
WINDOW = ("15:30", "18:45")

PEOPLE = [
    *STAFF,
    ("banquet-rental", "Banquet Rental", "Banquet Rental Team", "supplier"),
    ("decor-builder", "Decor Builder", "Decor Build Team", "supplier"),
    ("community-hall", "Community Hall", "Community Hall Team", "recipient"),
    ("drama-school", "Drama School", "Drama School Team", "recipient"),
    ("reading-room", "Reading Room", "Reading Room Team", "recipient"),
    ("photo-studio", "Photo Studio", "Photo Studio Team", "recipient"),
]

LOTS = [
    lot("R", "banquet-rental", "Round tables", "wood folding tables",
        "FREESTANDING_FURNITURE", "WOOD", (8, 14), (1500, 1500, 750), (1800, 1500), 120, WINDOW),
    lot("H", "banquet-rental", "Gold banquet chairs", "metal chairs",
        "FREESTANDING_FURNITURE", "METAL", (40, 3.5), (400, 420, 900), (3000, 900), 160, WINDOW),
    lot("K", "decor-builder", "Carpet tiles", "textile carpet tiles",
        "CARPET_TILE", "TEXTILE", (60, 1.5), (500, 500, 8), (250, 500), 70, WINDOW),
    lot("W", "decor-builder", "Backdrop panels", "nonstructural MDF display panels",
        "DISPLAY_PANEL_NONSTRUCTURAL", "MDF", (6, 13), (2000, 1000, 15), (250, 2000), 60, WINDOW),
    {
        "code": "X",
        "owner": "decor-builder",
        "title": "Powered neon name sign",
        "text": "1 powered branded neon display sign, 12 kg each, AED 30 for the lot.",
        "category": "POWERED_SIGN",
        "quantity": 1,
        "unit_mass_g": 12_000,
        "dims": None,
        "asking_price_fils": 3_000,
        "powered": True,
        "branding": "BRANDED",
    },
]  # fmt: skip

DEMANDS = [
    need("A", "community-hall", "Round tables", "wood folding tables", "FREESTANDING_FURNITURE", ["WOOD"],
         8, (1500, 1500, 750), 50, "Community hall", ("16:15", "18:45"), 260, "DEMO-PO-201"),
    need("B", "drama-school", "Banquet chairs", "metal chairs", "FREESTANDING_FURNITURE", ["METAL"],
         40, (400, 420, 900), 50, "Drama school", ("16:45", "17:30"), 250, "DEMO-PO-202"),
    need("C", "reading-room", "Carpet tiles", "textile carpet tiles", "CARPET_TILE", ["TEXTILE"],
         60, (500, 500, 8), 2, "Reading room", ("17:10", "18:00"), 160, "DEMO-PO-203"),
    need("D", "photo-studio", "Backdrop panels", "MDF display panels", "DISPLAY_PANEL_NONSTRUCTURAL", ["MDF"],
         6, (2000, 1000, 15), 20, "Photo studio", ("17:15", "18:10"), 160, "DEMO-PO-204"),
]  # fmt: skip

ROUTES = [
    route("Community hall", 25),
    route("Drama school", 20),
    route("Reading room", 30),
    route("Photo studio", 20),
]

SLOTS = [
    slot("V1-A", "V1", ("15:45", "17:05"), "Community hall", "15:45", 20, (300, 2500, 1800), 125, "15:45"),
    slot("V2-B", "V2", ("16:10", "17:25"), "Drama school", "16:10", 25, (300, 3500, 1200), 80, "16:05"),
    slot("V3-C", "V3", ("16:40", "17:55"), "Reading room", "16:40", 15, (150, 800, 1000), 75, "16:35"),
    slot("V4-D", "V4", ("17:00", "18:00"), "Photo studio", "17:00", 10, (150, 800, 2400), 85, "16:55"),
    slot("V1-A2", "V1", ("17:30", "18:45"), "Community hall", "17:30", 20, (300, 2500, 1800), 130, "17:20"),
]
