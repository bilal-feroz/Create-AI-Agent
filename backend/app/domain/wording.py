"""Every sentence the agent writes back to a message, in English and Arabic.

The gaps are filled from stored records only. The model never writes to anyone.
"""

import re

from app.agent.replies import Topic
from app.domain.enums import Role
from app.domain.reasons import Reason

SENTENCES: dict[str, tuple[str, str]] = {
    "unchanged": ("Nothing has changed yet.", "لم يتغير شيء بعد."),
    "seen": ("Thanks. The coordinator can see your message.", "شكراً. يستطيع المنسّق رؤية رسالتك."),
    "booked": ("{code} is booked.", "{code} محجوز."),
    "closed": ("{code} is closed.", "{code} مغلق."),
    "accepted": ("You accepted {code}. It is waiting for the others.", "وافقت على {code}، وهو بانتظار الآخرين."),
    "waiting": ("{code} is waiting for your answer until {until}.", "{code} بانتظار ردّك حتى {until}."),
    "nothing_to_do": ("You do not have to do anything now.", "ليس عليك فعل شيء الآن."),
    "accept": (
        "It sounds like you accept {code}. {terms} Confirm, and your answer counts.",
        "يبدو أنك توافق على {code}. {terms} أكّد ليُحتسب ردّك.",
    ),
    "decline": (
        "It sounds like you do not want {code}. Confirm, and the agent looks for someone else.",
        "يبدو أنك لا تريد {code}. أكّد ليبحث الوكيل عن جهة أخرى.",
    ),
    "cancel": (
        "It sounds like you want to cancel {code}. Confirm, and the agent looks for a replacement.",
        "يبدو أنك تريد إلغاء {code}. أكّد ليبحث الوكيل عن بديل.",
    ),
    "thanks": ("Thanks.", "شكراً."),
    "unclear": ("I could not tell what you want to do.", "لم أفهم ما الذي تريده."),
    "other_words": ("Write it in other words, or use the buttons.", "اكتبه بكلمات أخرى، أو استخدم الأزرار."),
    "only_this_offer": (
        "I can only answer about the times, places, items and costs of this offer. "
        "The coordinator can see your question.",
        "أستطيع الإجابة فقط عن أوقات هذا العرض وأماكنه وأغراضه وتكاليفه. يستطيع المنسّق رؤية سؤالك.",
    ),
    "offer_over": (
        "{code} is closed, so there is nothing to change. Newer offers are on this page.",
        "{code} مغلق، فلا يوجد ما يمكن تغييره. العروض الأحدث موجودة في هذه الصفحة.",
    ),
    "handover": (
        "The items are already being handed over, so the agent cannot change this any more.",
        "بدأ تسليم الأغراض بالفعل، لذلك لا يستطيع الوكيل تغيير ذلك الآن.",
    ),
    "told": ("The coordinator has been told.", "تم إبلاغ المنسّق."),
    "what_changes": (
        "I understood that something has to be different, but not what.",
        "فهمت أن شيئاً ما يجب أن يتغير، لكن لم أعرف ما هو.",
    ),
    "which_value": (
        "Which time, price or number do you need?",
        "ما الوقت أو السعر أو العدد الذي تحتاجه؟",
    ),
    "understood": ("I understood: {what}.", "فهمت: {what}."),
    "instead": ("{label} {after} instead of {before}", "{label} {after} بدلاً من {before}"),
    "does_not_add_up": (
        "That does not fit with the other times or numbers I have.",
        "هذا لا يتوافق مع الأوقات أو الأعداد الأخرى المسجّلة لديّ.",
    ),
    "check": ("Please check them.", "يرجى التحقق منها."),
    "vehicle_free": ("The vehicle is free from {start} to {end}.", "المركبة متاحة من {start} إلى {end}."),
    "still": ("{label} is still {now}. What should that be instead?", "{label} ما زال {now}. ماذا يجب أن يكون؟"),
    "split": (
        "Part of this need is already booked or delivered, so the agent cannot change it. "
        "The coordinator can see your message.",
        "جزء من هذا الطلب محجوز أو مُسلَّم بالفعل، لذلك لا يستطيع الوكيل تغييره. يستطيع المنسّق رؤية رسالتك.",
    ),
    "already_fits": ("{code} already fits that.", "{code} يناسب ذلك بالفعل."),
    "ends_booking": ("{code} is booked, so this ends that booking.", "{code} محجوز، وهذا ينهي الحجز."),
    "works": (
        "That works: {trip}. Confirm, and everyone gets a new offer.",
        "هذا ممكن: {trip}. أكّد وسيحصل الجميع على عرض جديد.",
    ),
    "no_trip": (
        "No trip fits that right now: {why}. If you confirm, {then}.",
        "لا توجد رحلة تناسب ذلك الآن: {why}. إذا أكّدت، {then}.",
    ),
    "keeps_looking": (
        "{code} closes and the agent keeps looking",
        "يُغلق {code} ويواصل الوكيل البحث",
    ),
    "asks_someone": (
        "{code} closes and the agent asks {whom} for a small change that would make a trip work",
        "يُغلق {code} ويطلب الوكيل من {whom} تغييراً بسيطاً يجعل الرحلة ممكنة",
    ),
    f"trip_{Role.SUPPLIER}": (
        "pickup {pickup}, {lot_price} for the lot",
        "الاستلام {pickup}، و{lot_price} للمجموعة",
    ),
    f"trip_{Role.RECIPIENT}": ("delivery {delivery}, {landed} in total", "التوصيل {delivery}، والمجموع {landed}"),
    f"trip_{Role.CARRIER}": (
        "load {pickup}, deliver {delivery}, {quote} for the trip",
        "التحميل {pickup}، والتوصيل {delivery}، و{quote} للرحلة",
    ),
    f"{Topic.COST}_{Role.SUPPLIER}": (
        "You get {lot_price} for the whole lot.",
        "تحصل على {lot_price} مقابل المجموعة كاملة.",
    ),
    f"{Topic.COST}_{Role.RECIPIENT}": (
        "The total is {landed}: {lot_price} for the items and {quote} for transport.",
        "المجموع {landed}: {lot_price} للأغراض و{quote} للنقل.",
    ),
    f"{Topic.COST}_{Role.CARRIER}": ("You get {quote} for the trip.", "تحصل على {quote} مقابل الرحلة."),
    Topic.PICKUP_TIME: (
        "Pickup is planned from {pickup} at gate {gate}.",
        "الاستلام مخطط من {pickup} عند البوابة {gate}.",
    ),
    Topic.DELIVERY_TIME: (
        "Delivery is planned from {delivery} at {destination}.",
        "التوصيل مخطط من {delivery} في {destination}.",
    ),
    Topic.PLACE: (
        "The items go from gate {gate} to {destination}.",
        "تنتقل الأغراض من البوابة {gate} إلى {destination}.",
    ),
    Topic.ITEMS: ("It is {quantity} × {item}, {mass} kg together.", "{quantity} × {item}، والوزن {mass} كجم."),
    Topic.VEHICLE: ("Vehicle {vehicle} brings the items.", "المركبة {vehicle} تنقل الأغراض."),
    Topic.ANSWER_DEADLINE: ("Answers are due by {expires}.", "آخر موعد للرد {expires}."),
}
LABELS = {
    "ready_from": ("Ready from", "جاهز من"),
    "available_until": ("Collect before", "الاستلام قبل"),
    "asking_price_fils": ("Price for the lot", "سعر المجموعة"),
    "receive_from": ("Receive from", "الاستقبال من"),
    "receive_until": ("Receive until", "الاستقبال حتى"),
    "max_landed_cost_fils": ("Most you pay, with delivery", "أقصى ما تدفعه مع التوصيل"),
    "loading_start": ("Loading starts", "بدء التحميل"),
    "quote_fils": ("Price for the trip", "سعر الرحلة"),
    "quantity": ("Number of items", "عدد القطع"),
}
WHOM = {
    Role.SUPPLIER: ("the supplier", "المورّد"),
    Role.RECIPIENT: ("the recipient", "المستلم"),
    Role.CARRIER: ("the carrier", "الناقل"),
}
YOU = ("you", "منك")
# What stands in the way, without the numbers of the other side.
OBSTACLES = {
    Reason.COST_CAP: (
        "the total would be more than the buyer or the event can pay",
        "المجموع أعلى مما يمكن للمشتري أو الفعالية دفعه",
    ),
    Reason.NO_RECEIVING_WINDOW: (
        "it would arrive outside the hours when someone can receive it",
        "ستصل خارج الأوقات التي يمكن فيها الاستلام",
    ),
    Reason.PICKUP_WINDOW: (
        "the vehicle would load before the items are ready or after they must be gone",
        "ستحمّل المركبة قبل جاهزية الأغراض أو بعد موعد إخلائها",
    ),
    Reason.DEADLINE_BUFFER: (
        "loading would end too close to the clearance time",
        "سينتهي التحميل قريباً جداً من موعد الإخلاء",
    ),
    Reason.SLOT_UNAVAILABLE: ("the vehicle would be back too late", "ستعود المركبة متأخرة جداً"),
    Reason.INSUFFICIENT_DECISION_WINDOW: (
        "there is too little time left for everyone to answer",
        "الوقت المتبقي لا يكفي ليردّ الجميع",
    ),
    Reason.QUOTE_EXPIRED: ("the price of the vehicle is no longer valid", "سعر المركبة لم يعد سارياً"),
    Reason.LOT_TOO_LARGE: ("there are more items than the buyer needs", "عدد القطع أكبر من حاجة المشتري"),
    Reason.GATE_NOT_AUTHORIZED: (
        "another vehicle is loading at the gate then",
        "مركبة أخرى تحمّل عند البوابة في ذلك الوقت",
    ),
    Reason.VEHICLE_CONFLICT: (
        "the vehicle is busy with another trip then",
        "المركبة مشغولة برحلة أخرى في ذلك الوقت",
    ),
}
NO_PARTNER = ("there is no matching partner and vehicle", "لا يوجد شريك ومركبة مناسبان")
MONEY = re.compile(r"AED (\d+(?:\.\d+)?)")
SPAN = re.compile(r"(\d\d:\d\d) to (\d\d:\d\d)")


class Words:
    """The sentences in the language someone wrote in."""

    def __init__(self, language: str = "en"):
        self.arabic = language == "ar"

    def pick(self, pair: tuple[str, str]) -> str:
        return pair[self.arabic]

    def value(self, text: object) -> str:
        """ "AED 190" and "19:00 to 19:20", the way this language writes them."""
        if not self.arabic:
            return str(text)
        return SPAN.sub(r"\1 إلى \2", MONEY.sub(r"\1 درهم", str(text)))

    def say(self, *names: str, **values: object) -> str:
        filled = {name: self.value(value) for name, value in values.items()}
        return " ".join(self.pick(SENTENCES[name]).format(**filled) for name in names)

    def label(self, field: str) -> str:
        return self.pick(LABELS[field])

    def in_words(self, changes: list[dict]) -> str:
        """Every changed fact, as "price for the lot AED 110 instead of AED 120"."""
        parts = []
        for c in changes:
            label = self.label(c["field"])
            label = label if self.arabic else label.lower()
            parts.append(self.say("instead", label=label, after=c["after"], before=c["before"]))
        return ("، " if self.arabic else ", ").join(parts)
