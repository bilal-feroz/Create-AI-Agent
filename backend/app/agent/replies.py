"""Sort free-text replies. A reply is never consent: it can only prompt a question back."""

import re

RULES = [
    (
        "possible_cancellation",
        r"\b(?:cancel|call(?:ing)? off|pull(?:ing)? out|no longer (?:need|want|available)|can(?:'|no)?t make it)\b"
        r"|إلغاء|ألغي|لم نعد",
    ),
    (
        "counteroffer",
        r"\b(?:unless|only if|instead|cheaper|discount|counter|how about|but (?:only|not|if))\b"
        r"|\baed\s*\d|بشرط|خصم",
    ),
    ("question", r"[?؟]|\b(?:when|where|what|which|who|how)\b|متى|أين|كم"),
    ("acknowledgement", r"\b(?:ok(?:ay)?|yes|thanks?|noted|sure|fine|agreed)\b|نعم|شكرا|موافق|تمام"),
]
ANSWERS = {
    "possible_cancellation": "It sounds like you may want to cancel. Nothing has changed yet. "
    "Use the cancel button on the offer to cancel it.",
    "counteroffer": "That looks like a condition or a new price. The offer has not changed. "
    "Accept it as written, or decline it and say why.",
    "question": "A coordinator can see your question. The offer and its deadline have not changed.",
    "acknowledgement": "Thanks. This message does not accept the offer. Use the accept button to do that.",
    "unclear": "I could not tell what you want to do. Nothing has changed. Please use the buttons on the offer.",
}


def classify(text: str) -> str:
    lowered = text.lower()
    return next((label for label, pattern in RULES if re.search(pattern, lowered)), "unclear")
