"""A concert stage on the waterfront, at night. A truck breaks down. Everything here is synthetic."""

from app.fixtures.parts import POLICY as POLICY
from app.fixtures.parts import STAFF, at, lot, need, route, slot

LABEL = "AFTERSHOW / Waterfront Stage Rescue (synthetic demo)"
START = at("20:00")
DEADLINE = at("23:45")
GATES = [{"code": "G1", "opens_at": at("20:30"), "closes_at": at("23:30"), "capacity": 1}]
WINDOW = ("20:30", "23:30")

PEOPLE = [
    *STAFF,
    ("stage-builder", "Stage Builder", "Stage Build Team", "supplier"),
    ("bar-fitter", "Bar Fitter", "Event Bar Team", "supplier"),
    ("school-stage", "School Theatre", "School Theatre Group", "recipient"),
    ("beach-cinema", "Beach Cinema", "Beach Cinema Team", "recipient"),
    ("youth-hostel", "Youth Hostel", "Youth Hostel Team", "recipient"),
    ("football-club", "Football Club", "Junior Football Club", "recipient"),
    ("driver-2", "Night Driver", "Carrier Two", "carrier"),
]

LOTS = [
    lot("W", "stage-builder", "Plywood screen panels", "nonstructural plywood display panels",
        "DISPLAY_PANEL_NONSTRUCTURAL", "PLYWOOD", (10, 11), (1200, 1200, 12), (300, 1200), 100, WINDOW),
    lot("B", "bar-fitter", "Bar counters", "wood display counters",
        "DISPLAY_COUNTER", "WOOD", (4, 24), (1800, 600, 1100), (4800, 1800), 90, WINDOW),
    lot("L", "bar-fitter", "Deck chairs", "wood chairs",
        "FREESTANDING_FURNITURE", "WOOD", (16, 6), (1050, 600, 850), (1600, 1100), 80, WINDOW),
    lot("G", "stage-builder", "Grass carpet tiles", "plastic carpet tiles",
        "CARPET_TILE", "PLASTIC", (40, 1.2), (500, 500, 30), (300, 500), 50, WINDOW),
    {
        "code": "X",
        "owner": "stage-builder",
        "title": "Powered LED screen part",
        "text": "1 powered branded LED display sign, 25 kg each, AED 50 for the lot.",
        "category": "POWERED_SIGN",
        "quantity": 1,
        "unit_mass_g": 25_000,
        "dims": None,
        "asking_price_fils": 5_000,
        "powered": True,
        "branding": "BRANDED",
    },
]  # fmt: skip

DEMANDS = [
    need("A", "school-stage", "Plywood panels", "plywood panels", "DISPLAY_PANEL_NONSTRUCTURAL", ["PLYWOOD"],
         10, (1200, 1200, 12), 5, "School theatre", ("21:15", "22:15"), 230, "DEMO-PO-101"),
    need("C", "beach-cinema", "Bar counters", "wood display counters", "DISPLAY_COUNTER", ["WOOD"],
         4, (1800, 600, 1100), 30, "Beach cinema", ("21:30", "23:20"), 245, "DEMO-PO-102"),
    need("D", "youth-hostel", "Deck chairs", "wood chairs", "FREESTANDING_FURNITURE", ["WOOD"],
         16, (1050, 600, 850), 40, "Youth hostel", ("22:00", "22:50"), 190, "DEMO-PO-103"),
    need("F", "football-club", "Grass tiles", "plastic carpet tiles", "CARPET_TILE", ["PLASTIC"],
         40, (500, 500, 30), 10, "Football club", ("22:10", "23:00"), 130, "DEMO-PO-104"),
]  # fmt: skip

ROUTES = [
    route("School theatre", 25),
    route("Beach cinema", 20),
    route("Youth hostel", 30),
    route("Football club", 15),
]

SLOTS = [
    slot("V1-A", "V1", ("20:45", "22:00"), "School theatre", "20:45", 20, (250, 1500, 2000), 120, "20:45"),
    slot("V2-C", "V2", ("21:10", "22:20"), "Beach cinema", "21:10", 20, (400, 6000, 2400), 130, "21:10"),
    slot("V3-D", "V3", ("21:35", "22:50"), "Youth hostel", "21:35", 15, (250, 2500, 1600), 95, "21:30"),
    slot("V4-F", "V4", ("22:00", "22:55"), "Football club", "22:00", 10, (150, 800, 1000), 60, "21:55"),
    slot("V5-C", "V5", ("22:20", "23:30"), "Beach cinema", "22:20", 20, (400, 6000, 2400), 150, "22:10",
         owner="driver-2"),
]  # fmt: skip
