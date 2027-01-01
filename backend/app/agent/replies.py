"""What someone means when they answer an offer in their own words.

A reading is never consent. It becomes a suggestion that the writer confirms with a button, or a question back.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from app.agent.extraction.bounded import CLOCK, DIGITS, PRICE, hhmm
from app.agent.extraction.draft import Day, Reading
from app.domain.enums import Role


class Intent(StrEnum):
    ACCEPT = "possible_acceptance"
    DECLINE = "possible_refusal"
    CANCEL = "possible_cancellation"
    CHANGE = "counteroffer"
    QUESTION = "question"
    NOTED = "acknowledgement"
    UNCLEAR = "unclear"


class Topic(StrEnum):
    PICKUP_TIME = "pickup_time"
    DELIVERY_TIME = "delivery_time"
    COST = "cost"
    PLACE = "place"
    ITEMS = "items"
    ANSWER_DEADLINE = "answer_deadline"
    VEHICLE = "vehicle"
    OTHER = "other"


# The facts each side may change by writing. Everything else goes through its form.
CHANGEABLE: dict[Role, tuple[str, ...]] = {
    Role.SUPPLIER: ("ready_from", "available_until", "asking_price_fils", "quantity"),
    Role.RECIPIENT: ("receive_from", "receive_until", "max_landed_cost_fils", "quantity"),
    Role.CARRIER: ("loading_start", "quote_fils"),
}


@dataclass(frozen=True)
class Situation:
    """What the reader may know: the writer's own side of one offer, and nothing about the others."""

    role: Role
    day: Day
    now: datetime
    deadline: datetime
    offer: dict[str, str]
    # Field -> what is stored now.
    current: dict[str, object]
    # When this side is due: loading for suppliers and carriers, arrival for recipients. For "an hour later".
    due: datetime | None = None


@dataclass(frozen=True)
class Understanding:
    intent: Intent
    reader: str
    # Field -> new value with the words it came from.
    changes: dict[str, Reading] = field(default_factory=dict)
    topic: Topic = Topic.OTHER


RULES: list[tuple[Intent, str]] = [
    (
        Intent.CANCEL,
        r"\b(?:cancel(?:led|ed)?|call(?:ing)?(?: it)? off|pull(?:ing)? out|no longer (?:need|want|available)"
        r"|can(?:'|no)?t make it(?!\s+(?:before|until|till|by|at))"
        r"|broke(?:n)? down|postponed|(?:can't|cannot) do it|already (?:sold|gave|threw)"
        r"|(?:they(?:'re| are)|it(?:'s| is)) (?:all )?gone)\b|n't need .*\bany ?more\b|إلغاء|ألغي|لم نعد|يحتفظ ب",
    ),
    (
        Intent.DECLINE,
        r"\b(?:we decline|refuse|not interested|no,? thanks?|no thank you|(?:we'?ll|have to|going to) pass"
        r"|(?:no|not enough|not have|not have any) (?:room|space)|not (?:work|suit)(?: for)? us"
        r"|not this (?:job|one|time))\b"
        r"|n't (?:have (?:\w+ )?(?:room|space)|(?:work|suit)(?: for)? us)\b"
        r"|نرفض|لسنا مهتمين|ما يناسبنا|ما نبي|ما (?:نقدر|نستطيع)(?!.*(?:قبل|بعد|حتى|الا|إلا))",
    ),
    (
        Intent.CHANGE,
        r"\b(?:unless|only (?:\w+ ){0,3}?(?:if|after|before|from|until|at)|instead|cheaper|discount|counter"
        r"|how about|late|later|earlier|delayed|but (?:only|not|if)|can(?:'|no)?t make it)\b|\baed\s*\d"
        r"|\d\s*(?:aed|dirhams?|درهم)|بشرط|خصم|فقط بعد|تأخر"
        r"|\b(?:do|make) it for \d|\d (?:all in|in total|max|for the (?:lot|load|trip))\b"
        r"|\b(?:only|just|actually) (?:need|want|have|take|got) \d|\b\d+ (?:of them|left)\b"
        r"|ما (?:نقدر|نستطيع).*(?:قبل|بعد)|n't be ready before|\bat the latest\b|\bhas to be\b.*\b(?:before|by)\b",
    ),
    (Intent.QUESTION, r"[?؟]|\b(?:when|where|what|which|who|how)\b|متى|أين|\bكم\b"),
    (
        Intent.ACCEPT,
        r"\b(?:we|i) (?:accept|agree|confirm)\b|\b(?:accepted|confirmed|deal|go ahead|send (?:it|them) over)\b"
        r"|\b(?:looks|sounds) (?:good|great|fine)\b|\b(?:works|fine) (?:for|with) (?:us|me)\b"
        r"|\bwe'?ll take (?:it|them|all)\b|نوافق|نقبل|موافقين",
    ),
    (
        Intent.NOTED,
        r"\b(?:ok(?:ay)?|yes|yep|hello|hi|thanks?|noted|sure|fine|agreed)\b"
        r"|نعم|شكرا|موافق|تمام|السلام عليكم|مرحبا",
    ),
]
TOPICS: list[tuple[Topic, str]] = [
    (Topic.COST, r"\b(?:cost|price|pay|how much)\b|كم السعر|بكم"),
    (Topic.PLACE, r"\bwhere\b|أين"),
    (Topic.ANSWER_DEADLINE, r"\b(?:answer|reply|decide) by\b|\bdeadline\b"),
    (Topic.PICKUP_TIME, r"\b(?:pick ?up|collect|load)\w*\b"),
    (Topic.DELIVERY_TIME, r"\b(?:deliver\w*|arriv\w*|when|what time)\b|متى"),
]
EARLIEST = re.compile(rf"(?:after|from|between|بعد|من)\s*(?:الساعة\s*)?{CLOCK}", re.IGNORECASE)
LATEST = re.compile(rf"(?:before|until|till|by|and|قبل|حتى)\s*(?:الساعة\s*)?{CLOCK}", re.IGNORECASE)
START_AT = re.compile(rf"(?:at|after|from|الساعة)\s*{CLOCK}", re.IGNORECASE)
CANNOT_BEFORE = re.compile(r"(?:\bnot|n't|\bcant)\b[^.]*\bbefore\b|ما (?:نقدر|نستطيع).*قبل", re.IGNORECASE)
MINUTES_LATE = re.compile(
    r"(\d{1,3})\s*min\w*\s+(?:late|delay\w*|behind)|تأخر\s+(\d{1,3}|خمس|عشر)\s*دق", re.IGNORECASE
)
ARABIC_MINUTES = {"خمس": 5, "عشر": 10}


# "150 all in", "could you do it for 150", "100 for the lot, not 80", without the currency.
PLAIN_PRICE = re.compile(
    r"(?:(?:do|make) it for|max(?:imum)?)\s+(\d+)\b"
    r"|\b(\d+) (?:all in|in total|max|for the (?:lot|load|trip))\b",
    re.IGNORECASE,
)
COUNT = re.compile(
    r"(?:only|just|actually)\s+(?:need|want|have|take|got)\s+(\d{1,5})\b(?!\s*(?:aed|dirham|min|hour))"
    r"|\b(\d{1,5}) (?:of them|left)\b",
    re.IGNORECASE,
)
SHIFT = re.compile(
    r"\b(?:(half an) hour|(an|one|two|\d) hours?|(\d{1,3}) min\w*) (later|earlier)\b", re.IGNORECASE
)
HOURS = {"an": 1, "one": 1, "two": 2}


# "before 8", "between 7:45 and 8:30". Which half of the day is meant follows from the evening itself.
SPOKEN = re.compile(r"\b(quarter past|half past|quarter to) (\d{1,2})\b", re.IGNORECASE)
BARE = re.compile(
    r"\b(after|before|until|till|by|from|between|and|at) (1[0-2]|0?[1-9])(?::([0-5]\d))?\b"
    r"(?!\s*(?:[ap]\.?m\b|aed|dirham|min|hour|of\b|items|pieces|left|all in|:))",
    re.IGNORECASE,
)
BARE_ARABIC = re.compile(
    r"(قبل|بعد|حتى)\s*(?:الساعة\s*)?(1[0-2]|[1-9])(?::([0-5]\d))?(?![\d:])(?:\s*(ونص|ونصف|وربع)(?!\w))?"
)
PARTS = {"ونص": "30", "ونصف": "30", "وربع": "15"}
NUMBER_WORDS = {
    w: str(n)
    for n, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), start=1)
}


def _evening(plain: str, at: Situation) -> str:
    """Writes loose times out in full, such as "before 8" as "before 20:00", when only one reading is possible."""
    words = "|".join(NUMBER_WORDS)
    plain = re.sub(
        rf"\b((?:past|to|after|before|until|by|at) )({words})\b",
        lambda m: m[1] + NUMBER_WORDS[m[2].lower()],
        plain,
        flags=re.IGNORECASE,
    )

    def spoken(m: re.Match) -> str:
        hour = int(m[2]) - (m[1].lower() == "quarter to")
        return f"{hour or 12}:{ {'quarter past': '15', 'half past': '30', 'quarter to': '45'}[m[1].lower()] }"

    def full(m: re.Match) -> str:
        arabic = m.re is BARE_ARABIC
        hour = int(m[2]) % 12
        minute = (arabic and PARTS.get(m[4])) or m[3] or "00"
        times = [f"{h:02d}:{minute}" for h in (hour, hour + 12)]
        possible = [t for t in times if at.now <= datetime.fromisoformat(at.day.at(t)) <= at.deadline]
        return f"{m[1]} {possible[0]}" if len(possible) == 1 else m[0]

    return BARE_ARABIC.sub(full, BARE.sub(full, SPOKEN.sub(spoken, plain)))


def classify(text: str) -> Intent:
    lowered = text.lower().replace("’", "'")
    return next((intent for intent, pattern in RULES if re.search(pattern, lowered)), Intent.UNCLEAR)


def by_rules(text: str, at: Situation | None) -> Understanding:
    """Knows a few phrasings. Used without a model, and when the model has read enough for today."""
    plain = text.translate(DIGITS).replace("’", "'")
    plain = _evening(plain, at) if at else plain
    intent = classify(plain)
    topic = next((t for t, pattern in TOPICS if re.search(pattern, plain.lower())), Topic.OTHER)
    changes = _changes(plain, at) if at and intent == Intent.CHANGE else {}
    return Understanding(intent, "fixed rules", changes, topic)


def _changes(plain: str, at: Situation) -> dict[str, Reading]:
    def time(pattern: re.Pattern) -> Reading | None:
        m = pattern.search(plain)
        clock = m and hhmm(m)
        return Reading(at.day.at(clock), m.start(), m.end()) if clock else None

    found: dict[str, Reading | None] = {}
    if at.role == Role.CARRIER:
        found["loading_start"] = time(START_AT)
        if late := MINUTES_LATE.search(plain):
            late_by = late[1] or late[2]
            start = at.current["loading_start"] + timedelta(minutes=ARABIC_MINUTES.get(late_by) or int(late_by))
            found["loading_start"] = Reading(start.isoformat(), late.start(), late.end())
    else:
        earliest, latest = time(EARLIEST), time(LATEST)
        # "We can't before 20:00" is about the start. "We need it before 20:00" is about the end.
        if CANNOT_BEFORE.search(plain):
            earliest, latest = latest or earliest, None
        found = dict(zip(CHANGEABLE[at.role][:2], (earliest, latest), strict=True))
    if at.due and (m := SHIFT.search(plain)):
        minutes = 30 if m[1] else int(m[3]) if m[3] else 60 * (HOURS.get(m[2].lower()) or int(m[2]))
        moved = at.due + timedelta(minutes=minutes if m[4].lower() == "later" else -minutes)
        found[CHANGEABLE[at.role][0]] = Reading(moved.isoformat(), m.start(), m.end())
    if m := PRICE.search(plain) or PLAIN_PRICE.search(plain):
        money = next(n for n in CHANGEABLE[at.role] if n.endswith("_fils"))
        found[money] = Reading(round(float(m[1] or m[2]) * 100), m.start(), m.end())
    if "quantity" in at.current and (m := COUNT.search(plain)):
        found["quantity"] = Reading(int(m[1] or m[2]), m.start(), m.end())
    return {name: reading for name, reading in found.items() if reading}
