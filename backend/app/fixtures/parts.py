"""Short ways to write scenario data. Every lot and need gets the message a person could have sent."""

from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Dubai")
SOURCE = "synthetic fixture"


def at(hhmm: str) -> datetime:
    """A clock time on the one day every scenario plays."""
    hour, minute = map(int, hhmm.split(":"))
    return datetime(2027, 1, 20, hour, minute, tzinfo=TZ)


CATEGORIES = ["DISPLAY_PANEL_NONSTRUCTURAL", "FREESTANDING_FURNITURE", "CARPET_TILE", "DISPLAY_COUNTER"]

POLICY = {
    "allowed_categories": CATEGORIES,
    "clearance_buffer_minutes": 15,
    "offer_ttl_minutes": 15,
    "min_notice_minutes": 10,
    "min_decision_minutes": 3,
    "max_offer_attempts": 2,
    "operation_budget_fils": 90_000,
    "auto_authority_fils": 25_000,
    "transaction_cap_fils": 60_000,
    "cancellation_fee_fils": 0,
}

# The venue and its first carrier are the same in every scenario. handle, display name, organisation, role
STAFF = [
    ("coordinator", "Venue Coordinator", "Venue Operations", "coordinator"),
    ("reviewer", "Safety and Cost Reviewer", "Venue Operations", "reviewer"),
    ("dispatcher", "Carrier Dispatcher", "Carrier One", "carrier"),
    ("driver", "Carrier Driver", "Carrier One", "carrier"),
]


def lot(code, owner, title, noun, category, material, pieces, size, packed, price, window, **other) -> dict:
    """pieces: how many and kg each. size: mm. packed: litres and longest side in mm. price: AED for the lot."""
    (quantity, each), (volume, longest), (ready, until) = pieces, packed, window
    return {
        "code": code,
        "owner": owner,
        "title": title,
        "text": f"{quantity} unbranded {noun}, {' x '.join(map(str, size))} mm, {each:g} kg each, good condition, "
        f"packed volume {volume} L, packed length {longest} mm, AED {price} for the lot. "
        f"Ready {ready}, collect before {until} at G1.",
        "category": category,
        "material": material,
        "quantity": quantity,
        "unit_mass_g": round(each * 1000),
        "dims": size,
        "packed_volume_l": volume,
        "max_packed_length_mm": longest,
        "asking_price_fils": price * 100,
        "gate_code": "G1",
        "ready_from": at(ready),
        "available_until": at(until),
        "condition": "GOOD",
        "branding": "UNBRANDED",
        "release_confirmed": True,
        "nonstructural_attested": True,
        "nonhazardous_attested": True,
        "powered": False,
        "brand_release_confirmed": False,
        **other,
    }


def need(code, owner, title, noun, category, materials, quantity, size, slack, place, window, most, ref) -> dict:
    """slack: accepted difference in mm. most: AED including delivery."""
    start, end = window
    return {
        "code": code,
        "owner": owner,
        "title": title,
        "text": f"Need {quantity} {noun}, {' x '.join(map(str, size))} mm +/- {slack} mm, max AED {most} landed. "
        f"Receive {start} to {end} at {place}. {ref}.",
        "category": category,
        "materials": materials,
        "quantity": quantity,
        "dims": size,
        "tolerance": (slack, slack, slack),
        "location": place,
        "receive_from": at(start),
        "receive_until": at(end),
        "max_landed_cost_fils": most * 100,
        "procurement_reference": ref,
    }


def route(destination: str, minutes: int) -> dict:
    return {"gate_code": "G1", "destination": destination, "travel_minutes": minutes}


def slot(code, vehicle, block, destination, loading, load_min, capacity, quote, expires, *, owner=None) -> dict:
    """capacity: kg, litres, longest side in mm. quote: AED."""
    weight_kg, volume_l, length_mm = capacity
    made = {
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
    return {**made, "owner": owner} if owner else made
