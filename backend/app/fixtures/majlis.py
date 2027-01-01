"""A desert camp at sunrise. The only other buyer is far away, so a person has to approve the cost. Synthetic."""

from app.fixtures.parts import POLICY as POLICY
from app.fixtures.parts import STAFF, at, lot, need, route, slot

LABEL = "AFTERSHOW / Desert Majlis Rescue (synthetic demo)"
START = at("06:30")
DEADLINE = at("10:30")
GATES = [{"code": "G1", "opens_at": at("07:00"), "closes_at": at("10:15"), "capacity": 1}]
WINDOW = ("07:00", "10:15")

PEOPLE = [
    *STAFF,
    ("tent-maker", "Tent Maker", "Tent Maker Team", "supplier"),
    ("camp-host", "Camp Host", "Camp Host Team", "supplier"),
    ("desert-lodge", "Desert Lodge", "Desert Lodge Team", "recipient"),
    ("mountain-camp", "Mountain Camp", "Mountain Camp Team", "recipient"),
    ("heritage-school", "Heritage School", "Heritage School Team", "recipient"),
    ("art-house", "Art House", "Art House Team", "recipient"),
    ("youth-centre", "Youth Centre", "Youth Centre Team", "recipient"),
]

LOTS = [
    lot("W", "tent-maker", "Carved wood screens", "nonstructural wood display panels",
        "DISPLAY_PANEL_NONSTRUCTURAL", "WOOD", (6, 16), (2000, 900, 40), (500, 2000), 110, WINDOW),
    lot("M", "camp-host", "Low majlis benches", "wood benches",
        "FREESTANDING_FURNITURE", "WOOD", (10, 11), (1800, 500, 350), (1400, 1800), 90, WINDOW),
    lot("R", "tent-maker", "Woven floor tiles", "textile carpet tiles",
        "CARPET_TILE", "TEXTILE", (30, 2.5), (1000, 1000, 12), (450, 1000), 80, WINDOW),
    lot("K", "camp-host", "Coffee counters", "wood display counters",
        "DISPLAY_COUNTER", "WOOD", (2, 32), (1600, 700, 1000), (2400, 1600), 60, WINDOW),
    lot("X", "camp-host", "Gas fire bowls", "metal fire bowls",
        "FREESTANDING_FURNITURE", "METAL", (3, 15), (700, 700, 500), (600, 700), 40, WINDOW,
        nonhazardous_attested=False),
]  # fmt: skip

DEMANDS = [
    need("A", "desert-lodge", "Carved screens", "wood display panels", "DISPLAY_PANEL_NONSTRUCTURAL", ["WOOD"],
         6, (2000, 900, 40), 20, "Desert lodge", ("07:50", "08:45"), 245, "DEMO-PO-301"),
    need("B", "mountain-camp", "Carved screens", "wood display panels", "DISPLAY_PANEL_NONSTRUCTURAL", ["WOOD"],
         6, (2000, 900, 40), 30, "Mountain camp", ("09:30", "11:30"), 320, "DEMO-PO-302"),
    need("C", "heritage-school", "Low benches", "wood benches", "FREESTANDING_FURNITURE", ["WOOD"],
         10, (1800, 500, 350), 40, "Heritage school", ("08:10", "09:00"), 200, "DEMO-PO-303"),
    need("D", "art-house", "Floor tiles", "textile carpet tiles", "CARPET_TILE", ["TEXTILE"],
         30, (1000, 1000, 12), 5, "Art house", ("08:25", "09:15"), 165, "DEMO-PO-304"),
    need("E", "youth-centre", "Coffee counters", "wood display counters", "DISPLAY_COUNTER", ["WOOD"],
         2, (1600, 700, 1000), 50, "Youth centre", ("08:55", "09:45"), 165, "DEMO-PO-305"),
]  # fmt: skip

ROUTES = [
    route("Desert lodge", 30), route("Mountain camp", 70), route("Heritage school", 25),
    route("Art house", 20), route("Youth centre", 30),
]  # fmt: skip

SLOTS = [
    slot("V1-A", "V1", ("07:15", "08:40"), "Desert lodge", "07:15", 20, (250, 1500, 2400), 125, "07:15"),
    slot("V2-C", "V2", ("07:40", "08:55"), "Heritage school", "07:40", 15, (250, 2000, 2000), 95, "07:35"),
    slot("V3-D", "V3", ("08:00", "09:05"), "Art house", "08:00", 15, (150, 800, 1200), 70, "07:55"),
    slot("V4-E", "V4", ("08:20", "09:35"), "Youth centre", "08:20", 15, (200, 3000, 2000), 90, "08:15"),
    slot("V5-B", "V5", ("08:45", "11:00"), "Mountain camp", "08:45", 20, (300, 2000, 2400), 190, "08:40"),
]
