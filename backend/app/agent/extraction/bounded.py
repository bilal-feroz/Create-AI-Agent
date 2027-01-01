"""Fixture-mode reader for English and Arabic. It knows a small set of phrasings and nothing else.

Anything it does not recognise stays unknown and becomes a question.
"""

import re

from app.agent.extraction.draft import Day, Draft, Reading, build

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫×", "0123456789.x")

CATEGORIES = [
    ("POWERED_SIGN", r"(?:powered|illuminated|led|electric)[\w\s-]*?sign|لوحة (?:مضيئة|كهربائية)"),
    ("STRUCTURAL_COMPONENT", r"\b(?:truss|load[- ]bearing|structural beam)\w*|جمالون"),
    ("DISPLAY_PANEL_NONSTRUCTURAL", r"\bpanels?\b|ألواح|لوح عرض"),
    ("CARPET_TILE", r"\bcarpet tiles?\b|بلاط(?:ات)? (?:سجاد|موكيت)"),
    ("DISPLAY_COUNTER", r"\b(?:display )?counters?\b|كاونتر(?:ات)?"),
    ("FREESTANDING_FURNITURE", r"\b(?:stools?|chairs?|tables?)\b|كراسي|مقاعد|طاولات"),
]
MATERIALS = [
    ("PLYWOOD", r"\bplywood\b|خشب رقائقي"),
    ("MDF", r"\bmdf\b"),
    ("WOOD", r"\bwood(?:en)?\b|خشب(?! رقائقي)"),
    ("METAL", r"\b(?:metal|steel|aluminium)\b|معدن(?:ية)?"),
    ("PLASTIC", r"\bplastic\b|بلاستيك"),
    ("TEXTILE", r"\b(?:textile|fabric)\b|نسيج|قماش"),
]
CONDITIONS = [
    ("DAMAGED", r"\b(?:damaged|broken|cracked)\b|تالف(?:ة)?|مكسور(?:ة)?"),
    ("GOOD", r"\b(?:good condition|intact)\b|حالة جيدة|سليمة"),
    ("FAIR", r"\bfair condition\b|حالة مقبولة"),
]
BRANDING = [
    ("UNBRANDED", r"\b(?:unbranded|no branding|no logos?)\b|(?:بدون|بلا) (?:علامة تجارية|شعار)"),
    ("BRANDED", r"\bbranded\b"),
]
NEGATED = re.compile(r"(?:\bnot|\bno longer|\bisn't|\baren't|\bnever|ليست?|غير)\s+(?:\w+\s+)?$", re.IGNORECASE)

NUM = r"(\d+(?:\.\d+)?)"
SIDES = re.compile(rf"{NUM}\s*x\s*{NUM}\s*x\s*{NUM}\s*(mm|cm|مم|سم)", re.IGNORECASE)
LEADING_COUNT = re.compile(
    r"(?:^|\bneed\s+|\bhave\s+|أحتاج\s+|نحتاج\s+|لدينا\s+)(\d{1,5})(?=\s+[^\W\d])", re.IGNORECASE
)
MASS = re.compile(rf"{NUM}\s*(?:kg|كجم|كغ)\s*(?:each|per|لكل|للواحد)", re.IGNORECASE)
VOLUME = re.compile(rf"(?:packed volume|حجم التغليف)\s*{NUM}\s*(?:l\b|litres?|لتر)", re.IGNORECASE)
PACKED_LENGTH = re.compile(rf"(?:packed length|طول التغليف)\s*{NUM}\s*(?:mm|مم)", re.IGNORECASE)
PRICE = re.compile(rf"(?:(?:aed|dhs?)\s*{NUM}|{NUM}\s*(?:aed|dirhams?|درهم))", re.IGNORECASE)
FOREIGN = re.compile(r"(?:usd|us\$|\$|€|eur|gbp|£|sar)\s*\d", re.IGNORECASE)
TOLERANCE = re.compile(rf"(?:\+/-|±)\s*{NUM}\s*(?:mm|مم)", re.IGNORECASE)
# "18:45", "6:45pm", "6 p.m.", "6:45 مساءً". The half of the day is its own group.
HALF = r"([ap]\.?m\b\.?|(?:صباحا|مساء|ص|م)(?!\w)ً?)"
CLOCK = rf"(?:([01]?\d|2[0-3]):([0-5]\d)(?!\d)(?:\s*{HALF})?|(1[0-2]|0?[1-9])\s*{HALF})"
CLOCK_GROUPS = 5
READY = re.compile(
    rf"(?:ready|dismantled by|available from|جاهزة?(?: الساعة)?)\s*(?:at\s*)?{CLOCK}", re.IGNORECASE
)
UNTIL = re.compile(rf"(?:before|until|by the latest|قبل|حتى)\s*(?:الساعة\s*)?{CLOCK}", re.IGNORECASE)
RECEIVE = re.compile(
    rf"(?:receive|receiving|الاستلام)\s*(?:from\s*|من\s*)?{CLOCK}\s*(?:to|until|-|–|إلى|حتى)\s*{CLOCK}",
    re.IGNORECASE,
)
PLACE = re.compile(r"\b(?:at|to)\s+(Workshop\s+[A-Z])\b|(?:في|إلى)\s+(Workshop\s+[A-Z])\b")
REFERENCE = re.compile(r"\b((?:DEMO-)?PO-\d{3,})\b")


def _vocabulary(text: str, table: list[tuple[str, str]]) -> list[Reading]:
    """First matching entry wins for the same words, so 'powered sign' is not also a panel."""
    out: list[Reading] = []
    for value, pattern in table:
        for m in re.finditer(pattern, text, re.IGNORECASE):
            overlaps = any(m.start() < r.end and r.start < m.end() for r in out)
            if not overlaps and not NEGATED.search(text[: m.start()]):
                out.append(Reading(value, m.start(), m.end()))
    return out


def _numbers(text: str, pattern: re.Pattern, convert) -> list[Reading]:
    out = []
    for m in pattern.finditer(text):
        raw = next(g for g in m.groups() if g is not None)
        out.append(Reading(convert(float(raw)), m.start(), m.end()))
    return out


def _hhmm(m: re.Match, first: int = 1, half: str | None = None) -> str | None:
    """The CLOCK that starts at this group on the 24 hour clock. None if it could be morning or evening."""
    long_hour, minute, long_half, short_hour, short_half = m.groups()[first - 1 : first - 1 + CLOCK_GROUPS]
    hour, half = long_hour or short_hour, long_half or short_half or half
    if half is None:
        return f"{hour}:{minute}" if len(hour) == 2 else None
    if int(hour) <= 12:  # "18:45 pm" already says which half it is.
        hour = int(hour) % 12 + (12 if half[0].lower() in "pم" else 0)
    return f"{hour}:{minute or '00'}"


def _times(text: str, pattern: re.Pattern, day: Day) -> list[Reading]:
    found = [(m, _hhmm(m)) for m in pattern.finditer(text)]
    return [Reading(day.at(hhmm), m.start(), m.end()) for m, hhmm in found if hhmm]


def _range(text: str, pattern: re.Pattern, day: Day) -> tuple[list[Reading], list[Reading]]:
    """From and until. In "6:30 to 8pm" the pm belongs to both."""
    starts, ends = [], []
    for m in pattern.finditer(text):
        half = m[CLOCK_GROUPS + 3] or m[CLOCK_GROUPS + 5]
        for out, hhmm in ((starts, _hhmm(m, half=half)), (ends, _hhmm(m, CLOCK_GROUPS + 1))):
            if hhmm:
                out.append(Reading(day.at(hhmm), m.start(), m.end()))
    return starts, ends


def read(kind: str, original: str, day: Day) -> Draft:
    # Translating digits one for one keeps every position valid in the original text.
    text = original.translate(DIGITS)
    found: dict[str, list[Reading]] = {
        "category": _vocabulary(text, CATEGORIES),
        "quantity": _numbers(text, LEADING_COUNT, int),
    }
    for m in SIDES.finditer(text):
        scale = 10 if m[4].lower() in ("cm", "سم") else 1
        for name, raw in zip(("length_mm", "width_mm", "height_mm"), m.groups()[:3], strict=True):
            found.setdefault(name, []).append(Reading(round(float(raw) * scale), m.start(), m.end()))
    questions = []
    prices = _numbers(text, PRICE, lambda v: round(v * 100))
    if FOREIGN.search(text):
        prices = []
        questions.append("Prices have to be in AED. What is the amount in AED?")
    materials = _vocabulary(text, MATERIALS)

    if kind == "lot":
        found |= {
            "material": materials,
            "condition": _vocabulary(text, CONDITIONS),
            "branding": _vocabulary(text, BRANDING),
            "unit_mass_g": _numbers(text, MASS, lambda v: round(v * 1000)),
            "packed_volume_l": _numbers(text, VOLUME, round),
            "max_packed_length_mm": _numbers(text, PACKED_LENGTH, round),
            "asking_price_fils": prices,
            "ready_from": _times(text, READY, day),
            "available_until": _times(text, UNTIL, day),
        }
    else:
        if materials:
            values = sorted({r.value for r in materials})
            first, last = min(r.start for r in materials), max(r.end for r in materials)
            found["materials"] = [Reading(values, first, last)]
        found["tolerance_mm"] = _numbers(text, TOLERANCE, round)
        found["max_landed_cost_fils"] = prices
        found["receive_from"], found["receive_until"] = _range(text, RECEIVE, day)
        found["location"] = [Reading(m[1] or m[2], m.start(), m.end()) for m in PLACE.finditer(text)]
        found["procurement_reference"] = [Reading(m[1], m.start(), m.end()) for m in REFERENCE.finditer(text)]
    return build(kind, original, "fixture", found, questions)
