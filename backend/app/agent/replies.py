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
        r"|can(?:'|no)?t make it(?!\s+(?:before|until|till|by|at)))\b|إلغاء|ألغي|لم نعد",
    ),
    (Intent.DECLINE, r"\b(?:we decline|refuse|not interested|no,? thanks?|no thank you)\b|نرفض|لسنا مهتمين"),
    (
        Intent.CHANGE,
        r"\b(?:unless|only (?:\w+ ){0,3}?(?:if|after|before|from|until|at)|instead|cheaper|discount|counter"
        r"|how about|late|delayed|but (?:only|not|if)|can(?:'|no)?t make it)\b|\baed\s*\d"
        r"|\d\s*(?:aed|dirhams?|درهم)|بشرط|خصم|فقط بعد|تأخر",
    ),
    (Intent.QUESTION, r"[?؟]|\b(?:when|where|what|which|who|how)\b|متى|أين|كم"),
    (Intent.ACCEPT, r"\b(?:we|i) (?:accept|agree|confirm)\b|\baccepted\b|نوافق|نقبل"),
    (Intent.NOTED, r"\b(?:ok(?:ay)?|yes|thanks?|noted|sure|fine|agreed)\b|نعم|شكرا|موافق|تمام"),
]
TOPICS: list[tuple[Topic, str]] = [
    (Topic.COST, r"\b(?:cost|price|pay|how much)\b|كم السعر|بكم"),
    (Topic.PLACE, r"\bwhere\b|أين"),
    (Topic.ANSWER_DEADLINE, r"\b(?:answer|reply|decide) by\b|\bdeadline\b"),
    (Topic.PICKUP_TIME, r"\b(?:pick ?up|collect|load)\w*\b"),
    (Topic.DELIVERY_TIME, r"\b(?:deliver\w*|arriv\w*|when|what time)\b|متى"),
]
EARLIEST = re.compile(rf"(?:after|from|بعد|من)\s*(?:الساعة\s*)?{CLOCK}", re.IGNORECASE)
LATEST = re.compile(rf"(?:before|until|till|by|قبل|حتى)\s*(?:الساعة\s*)?{CLOCK}", re.IGNORECASE)
START_AT = re.compile(rf"(?:at|after|from|الساعة)\s*{CLOCK}", re.IGNORECASE)
CANNOT_BEFORE = re.compile(r"(?:not|can(?:'|no)?t)\b[^.]*\bbefore\b", re.IGNORECASE)
MINUTES_LATE = re.compile(r"(\d{1,3})\s*min\w*\s+(?:late|delay\w*|behind)|تأخر\s+(\d{1,3})\s*دق", re.IGNORECASE)


def classify(text: str) -> Intent:
    lowered = text.lower()
    return next((intent for intent, pattern in RULES if re.search(pattern, lowered)), Intent.UNCLEAR)


def by_rules(text: str, at: Situation | None) -> Understanding:
    """Knows a few phrasings. Used without a model, and when the model has read enough for today."""
    plain = text.translate(DIGITS)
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
            start = at.current["loading_start"] + timedelta(minutes=int(late[1] or late[2]))
            found["loading_start"] = Reading(start.isoformat(), late.start(), late.end())
    else:
        earliest, latest = time(EARLIEST), time(LATEST)
        # "We can't before 20:00" is about the start. "We need it before 20:00" is about the end.
        if CANNOT_BEFORE.search(plain):
            earliest, latest = latest or earliest, None
        found = dict(zip(CHANGEABLE[at.role][:2], (earliest, latest), strict=True))
    if m := PRICE.search(plain):
        money = next(n for n in CHANGEABLE[at.role] if n.endswith("_fils"))
        found[money] = Reading(round(float(m[1] or m[2]) * 100), m.start(), m.end())
    return {name: reading for name, reading in found.items() if reading}
