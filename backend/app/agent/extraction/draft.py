"""What reading a message can produce: a draft with the exact words behind each value.

A draft is never eligible for planning. A person has to check and confirm it first.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

LOT_FIELDS = {
    "category": "What type of item is it?",
    "material": "What is it made of?",
    "quantity": "How many are there?",
    "unit_mass_g": "How much does one weigh, in kg?",
    "length_mm": "What are the length, width and height in mm?",
    "width_mm": None,
    "height_mm": None,
    "packed_volume_l": "What is the packed volume in litres?",
    "max_packed_length_mm": "What is the longest packed side in mm?",
    "condition": "What condition are they in?",
    "branding": "Do they carry any branding?",
    "asking_price_fils": "What is the price for the whole lot, in AED?",
    "ready_from": "From what time can they be collected?",
    "available_until": "Until what time can they be collected?",
}
DEMAND_FIELDS = {
    "category": "What type of item do you need?",
    "materials": "Which materials are acceptable?",
    "quantity": "How many do you need?",
    "length_mm": "What length, width and height do you need, in mm?",
    "width_mm": None,
    "height_mm": None,
    "tolerance_mm": "How far from those dimensions is still acceptable, in mm?",
    "max_landed_cost_fils": "What is the most you can pay including delivery, in AED?",
    "receive_from": "From what time can you receive them?",
    "receive_until": "Until what time can you receive them?",
    "location": "Where should they be delivered?",
    "procurement_reference": "What is your purchase reference?",
}
FIELDS = {"lot": LOT_FIELDS, "demand": DEMAND_FIELDS}

INJECTION = (
    "ignore previous", "ignore all", "ignore the", "disregard", "system prompt", "system:", "you are now",
    "mark as confirmed", "mark as approved", "approve this", "auto-approve", "تجاهل", "وافق تلقائيا",
)  # fmt: skip


@dataclass(frozen=True)
class Reading:
    """One value and the exact text it came from."""

    value: object
    start: int
    end: int


@dataclass
class Draft:
    parser: str
    status: str = "REVIEW_REQUIRED"
    language: str = "en"
    fields: dict[str, dict] = field(default_factory=dict)
    questions: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Day:
    """Turns a clock time in a message into a full timestamp on the teardown day."""

    date: date
    timezone: str

    def at(self, hhmm: str) -> str:
        hour, minute = map(int, hhmm.split(":"))
        return datetime.combine(self.date, time(hour, minute), ZoneInfo(self.timezone)).isoformat()


def language_of(text: str) -> str:
    arabic = sum("\u0600" <= ch <= "\u06ff" for ch in text)
    return "ar" if arabic > len(text) * 0.2 else "en"


def build(kind: str, text: str, parser: str, found: dict[str, list[Reading]], questions: list[str] = ()) -> Draft:
    """Keep single clear readings. Missing or contradictory ones become questions."""
    draft = Draft(parser=parser, language=language_of(text), questions=list(questions))
    for name, question in FIELDS[kind].items():
        readings = found.get(name, [])
        values = {repr(r.value) for r in readings}
        if len(values) == 1:
            r = readings[0]
            draft.fields[name] = {
                "value": r.value, "span": text[r.start : r.end], "start": r.start, "end": r.end, "status": "read",
            }  # fmt: skip
            continue
        spans = [text[r.start : r.end] for r in readings]
        draft.fields[name] = {
            "value": None, "span": None, "start": None, "end": None,
            "status": "conflict" if readings else "missing",
        }  # fmt: skip
        if readings:
            draft.questions.append(f"The text says both {' and '.join(dict.fromkeys(spans))}. Which is right?")
        elif question:
            draft.questions.append(question)
    lowered = text.lower()
    if any(marker in lowered for marker in INJECTION):
        draft.questions.insert(0, "The text contains instructions. They were ignored; only facts were read.")
    unread = [n for n, f in draft.fields.items() if f["status"] != "read"]
    draft.status = "DRAFTED" if not unread else "REVIEW_REQUIRED"
    return draft
