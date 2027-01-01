"""Made-up messages a visitor can try, with the facts a careful reader finds in them.

They are worded the way people write, so the fixed rules miss a fact or two and ask for it.
"""

from typing import Any, Literal

from pydantic import BaseModel

from app.fixtures.canonical import at


class Example(BaseModel):
    kind: Literal["lot", "demand"]
    language: Literal["en", "ar"]
    title: str
    text: str


_LOT = {
    "category": "DISPLAY_PANEL_NONSTRUCTURAL",
    "material": "MDF",
    "quantity": 6,
    "unit_mass_g": 10_000,
    "length_mm": 1200,
    "width_mm": 600,
    "height_mm": 18,
    "packed_volume_l": 120,
    "max_packed_length_mm": 1200,
    "condition": "GOOD",
    "branding": "UNBRANDED",
    "ready_from": at("18:45").isoformat(),
    "available_until": at("21:30").isoformat(),
    "asking_price_fils": 6_000,
}
_NEED = {
    "category": "FREESTANDING_FURNITURE",
    "materials": ["WOOD"],
    "quantity": 10,
    "length_mm": 400,
    "width_mm": 400,
    "height_mm": 750,
    "tolerance_mm": 20,
    "max_landed_cost_fils": 18_000,
    "receive_from": at("19:45").isoformat(),
    "receive_until": at("20:30").isoformat(),
    "location": "Workshop C",
    "procurement_reference": "PO-118",
}

EXAMPLES: list[tuple[Example, dict[str, Any]]] = [
    (
        Example(
            kind="lot",
            language="en",
            title="MDF panels",
            text="Hi, we have 6 MDF panels left from our stand, no logos, 1200 x 600 x 18 mm, 10 kg each, "
            "good condition. Stacked they take about 120 litres and the longest side is 1.2 m. "
            "Ready 6:45pm, please collect before 9:30pm at G1. AED 60 for all of them is fine.",
        ),
        _LOT,
    ),
    (
        Example(
            kind="lot",
            language="ar",
            title="ألواح MDF",
            text="مرحبا، لدينا 6 ألواح عرض MDF بدون شعار، 1200 × 600 × 18 مم، 10 كجم لكل لوح، حالة جيدة. "
            "مكدسة تأخذ حوالي 120 لتر وأطول ضلع 1.2 متر. "
            "جاهزة الساعة 6:45 مساءً، والاستلام حتى 9:30 مساءً عند البوابة G1. السعر 60 درهم للكل.",
        ),
        _LOT,
    ),
    (
        Example(
            kind="demand",
            language="en",
            title="Wooden stools",
            text="Hello, we need 10 wooden stools for our booth, 400 x 400 x 750 mm, give or take 20 mm. "
            "Our budget is AED 180 delivered. We can receive 7:45pm to 8:30pm at Workshop C. Reference PO-118.",
        ),
        _NEED,
    ),
    (
        Example(
            kind="demand",
            language="ar",
            title="كراسي خشب",
            text="مرحبا، نحتاج 10 كراسي خشب لجناحنا، 400 × 400 × 750 مم، بزيادة أو نقصان 20 مم. "
            "الميزانية 180 درهم مع التوصيل. الاستلام من 7:45 مساءً إلى 8:30 مساءً في Workshop C. المرجع PO-118.",
        ),
        _NEED,
    ),
]
