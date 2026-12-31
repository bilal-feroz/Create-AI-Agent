"""Canonical demo scenario. Every person, price, time and route here is synthetic.

Expected results are not stored. The planner, worker and participants have to produce them.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Dubai")
LABEL = "AFTERSHOW / Dubai Exhibition Rescue (synthetic demo)"
SOURCE = "synthetic fixture"


def at(hhmm: str) -> datetime:
    hour, minute = map(int, hhmm.split(":"))
    return datetime(2027, 1, 20, hour, minute, tzinfo=TZ)


START = at("18:15")
DEADLINE = at("22:00")

POLICY = {
    "allowed_categories": [
        "DISPLAY_PANEL_NONSTRUCTURAL",
        "FREESTANDING_FURNITURE",
        "CARPET_TILE",
        "DISPLAY_COUNTER",
    ],
    "clearance_buffer_minutes": 15,
    "offer_ttl_minutes": 15,
    "min_notice_minutes": 10,
    "min_decision_minutes": 3,
    "max_offer_attempts": 2,
    "operation_budget_fils": 60_000,
    "auto_authority_fils": 25_000,
    "transaction_cap_fils": 60_000,
    "cancellation_fee_fils": 0,
}

GATES = [{"code": "G1", "opens_at": at("18:45"), "closes_at": at("21:45"), "capacity": 1}]

# handle, display name, organisation, role
PEOPLE = [
    ("coordinator", "Venue Coordinator", "Venue Operations", "coordinator"),
    ("reviewer", "Safety and Cost Reviewer", "Venue Operations", "reviewer"),
    ("supplier-a", "Supplier A", "Supplier A Stands", "supplier"),
    ("supplier-b", "Supplier B", "Supplier B Interiors", "supplier"),
    ("recipient-a", "Recipient A", "Recipient A Events", "recipient"),
    ("recipient-b", "Recipient B", "Recipient B Events", "recipient"),
    ("recipient-c", "Recipient C", "Recipient C Events", "recipient"),
    ("recipient-d", "Recipient D", "Recipient D Events", "recipient"),
    ("recipient-e", "Recipient E", "Recipient E Events", "recipient"),
    ("dispatcher", "Carrier Dispatcher", "Carrier One", "carrier"),
    ("driver", "Carrier Driver", "Carrier One", "carrier"),
]

_LOT_DEFAULTS = {
    "gate_code": "G1",
    "ready_from": at("18:45"),
    "available_until": at("21:45"),
    "condition": "GOOD",
    "branding": "UNBRANDED",
    "release_confirmed": True,
    "nonstructural_attested": True,
    "nonhazardous_attested": True,
    "powered": False,
    "brand_release_confirmed": False,
}

LOTS = [
    {
        **_LOT_DEFAULTS,
        "code": "P",
        "owner": "supplier-a",
        "title": "Plywood display panels",
        "text": "8 unbranded nonstructural plywood display panels, 1200 x 600 x 18 mm, 12 kg each, "
        "good condition, packed volume 400 L, packed length 1200 mm, AED 80 for the lot. "
        "Dismantled by 18:45, collect before 21:45 at G1.",
        "category": "DISPLAY_PANEL_NONSTRUCTURAL",
        "material": "PLYWOOD",
        "quantity": 8,
        "unit_mass_g": 12_000,
        "dims": (1200, 600, 18),
        "packed_volume_l": 400,
        "max_packed_length_mm": 1200,
        "asking_price_fils": 8_000,
    },
    {
        **_LOT_DEFAULTS,
        "code": "S",
        "owner": "supplier-a",
        "title": "Freestanding stools",
        "text": "6 unbranded wood stools, 400 x 400 x 750 mm, 5 kg each, good condition, "
        "packed volume 1000 L, packed length 750 mm, AED 60 for the lot. "
        "Ready 18:45, collect before 21:45 at G1.",
        "category": "FREESTANDING_FURNITURE",
        "material": "WOOD",
        "quantity": 6,
        "unit_mass_g": 5_000,
        "dims": (400, 400, 750),
        "packed_volume_l": 1000,
        "max_packed_length_mm": 750,
        "asking_price_fils": 6_000,
    },
    {
        **_LOT_DEFAULTS,
        "code": "T",
        "owner": "supplier-b",
        "title": "Carpet tiles",
        "text": "20 unbranded textile carpet tiles, 500 x 500 x 8 mm, 1.5 kg each, good condition, "
        "packed volume 100 L, packed length 500 mm, AED 40 for the lot. "
        "Ready 18:45, collect before 21:45 at G1.",
        "category": "CARPET_TILE",
        "material": "TEXTILE",
        "quantity": 20,
        "unit_mass_g": 1_500,
        "dims": (500, 500, 8),
        "packed_volume_l": 100,
        "max_packed_length_mm": 500,
        "asking_price_fils": 4_000,
    },
    {
        **_LOT_DEFAULTS,
        "code": "C",
        "owner": "supplier-b",
        "title": "Freestanding display counters",
        "text": "4 unbranded wood display counters, 1500 x 600 x 950 mm, 20 kg each, good condition, "
        "packed volume 3500 L, packed length 1500 mm, AED 50 for the lot. "
        "Ready 18:45, collect before 21:45 at G1.",
        "category": "DISPLAY_COUNTER",
        "material": "WOOD",
        "quantity": 4,
        "unit_mass_g": 20_000,
        "dims": (1500, 600, 950),
        "packed_volume_l": 3500,
        "max_packed_length_mm": 1500,
        "asking_price_fils": 5_000,
    },
    {
        **_LOT_DEFAULTS,
        "code": "X",
        "owner": "supplier-b",
        "title": "Powered branded sign",
        "text": "1 powered branded display sign, 18 kg each, AED 20 for the lot.",
        "category": "POWERED_SIGN",
        "material": None,
        "quantity": 1,
        "unit_mass_g": 18_000,
        "dims": None,
        "packed_volume_l": None,
        "max_packed_length_mm": None,
        "condition": None,
        "ready_from": None,
        "available_until": None,
        "asking_price_fils": 2_000,
        "powered": True,
        "branding": "BRANDED",
        "release_confirmed": False,
        "nonstructural_attested": False,
        "nonhazardous_attested": False,
    },
]

DEMANDS = [
    {
        "code": "A",
        "owner": "recipient-a",
        "title": "Plywood panels",
        "text": "Need 8 plywood panels, 1200 x 600 x 18 mm +/- 5 mm, max AED 210 landed. "
        "Receive 19:35 to 20:10 at Workshop A. DEMO-PO-001.",
        "category": "DISPLAY_PANEL_NONSTRUCTURAL",
        "materials": ["PLYWOOD"],
        "quantity": 8,
        "dims": (1200, 600, 18),
        "tolerance": (5, 5, 5),
        "location": "Workshop A",
        "receive_from": at("19:35"),
        "receive_until": at("20:10"),
        "max_landed_cost_fils": 21_000,
        "procurement_reference": "DEMO-PO-001",
    },
    {
        "code": "B",
        "owner": "recipient-b",
        "title": "Plywood panels",
        "text": "Need 8 plywood panels, 1200 x 600 x 18 mm +/- 10 mm, max AED 230 landed. "
        "Receive 19:50 to 20:30 at Workshop B. DEMO-PO-002.",
        "category": "DISPLAY_PANEL_NONSTRUCTURAL",
        "materials": ["PLYWOOD"],
        "quantity": 8,
        "dims": (1200, 600, 18),
        "tolerance": (10, 10, 10),
        "location": "Workshop B",
        "receive_from": at("19:50"),
        "receive_until": at("20:30"),
        "max_landed_cost_fils": 23_000,
        "procurement_reference": "DEMO-PO-002",
    },
    {
        "code": "C",
        "owner": "recipient-c",
        "title": "Stools",
        "text": "Need 6 wood stools, 400 x 400 x 750 mm +/- 20 mm, max AED 150 landed. "
        "Receive 19:45 to 20:30 at Workshop C. DEMO-PO-003.",
        "category": "FREESTANDING_FURNITURE",
        "materials": ["WOOD", "METAL"],
        "quantity": 6,
        "dims": (400, 400, 750),
        "tolerance": (20, 20, 20),
        "location": "Workshop C",
        "receive_from": at("19:45"),
        "receive_until": at("20:30"),
        "max_landed_cost_fils": 15_000,
        "procurement_reference": "DEMO-PO-003",
    },
    {
        "code": "D",
        "owner": "recipient-d",
        "title": "Carpet tiles",
        "text": "Need 20 textile carpet tiles, 500 x 500 x 8 mm +/- 2 mm, max AED 120 landed. "
        "Receive 20:10 to 20:40 at Workshop D. DEMO-PO-004.",
        "category": "CARPET_TILE",
        "materials": ["TEXTILE"],
        "quantity": 20,
        "dims": (500, 500, 8),
        "tolerance": (2, 2, 2),
        "location": "Workshop D",
        "receive_from": at("20:10"),
        "receive_until": at("20:40"),
        "max_landed_cost_fils": 12_000,
        "procurement_reference": "DEMO-PO-004",
    },
    {
        "code": "E",
        "owner": "recipient-e",
        "title": "Display counters",
        "text": "Need 4 wood display counters, 1000 x 600 x 950 mm, max AED 200 landed. "
        "Receive 19:45 to 20:45 at Workshop E. DEMO-PO-005.",
        "category": "DISPLAY_COUNTER",
        "materials": ["WOOD"],
        "quantity": 4,
        "dims": (1000, 600, 950),
        "tolerance": (50, 50, 30),
        "location": "Workshop E",
        "receive_from": at("19:45"),
        "receive_until": at("20:45"),
        "max_landed_cost_fils": 20_000,
        "procurement_reference": "DEMO-PO-005",
    },
]

ROUTES = [
    {"gate_code": "G1", "destination": "Workshop A", "travel_minutes": 20},
    {"gate_code": "G1", "destination": "Workshop B", "travel_minutes": 35},
    {"gate_code": "G1", "destination": "Workshop C", "travel_minutes": 15},
    {"gate_code": "G1", "destination": "Workshop D", "travel_minutes": 15},
]


def _slot(code, vehicle, block, destination, loading, load_min, capacity, quote, expires):
    weight_kg, volume_l, length_mm = capacity
    return {
        "code": code,
        "vehicle": vehicle,
        "block_start": at(block[0]),
        "block_end": at(block[1]),
        "gate_code": "G1",
        "destinations": [destination],
        "loading_start": at(loading),
        "loading_minutes": load_min,
        "unloading_minutes": 10,
        "max_weight_g": weight_kg * 1000,
        "max_volume_l": volume_l,
        "max_length_mm": length_mm,
        "quote_fils": quote * 100,
        "quote_expires_at": at(expires),
    }


SLOTS = [
    _slot("V1-A", "V1", ("19:00", "20:15"), "Workshop A", "19:00", 20, (250, 1500, 1600), 110, "19:00"),
    _slot("V1-B", "V1", ("19:00", "20:15"), "Workshop B", "19:00", 20, (250, 1500, 1600), 135, "19:00"),
    _slot("V2-C", "V2", ("19:25", "20:15"), "Workshop C", "19:25", 15, (200, 1500, 1200), 70, "19:20"),
    _slot("V3-D", "V3", ("19:45", "20:35"), "Workshop D", "19:45", 15, (100, 500, 1000), 70, "19:40"),
]
