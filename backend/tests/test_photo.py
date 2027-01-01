"""One photo becomes several drafts. What cannot be seen is asked, never guessed."""

import base64

import pytest
from fastapi.testclient import TestClient

from app.agent import extraction
from app.agent.extraction import photo
from app.agent.extraction.draft import Day
from app.agent.extraction.photo import PhotoFact, PhotoItem, PhotoReading
from app.api import limits
from app.config import get_settings
from app.fixtures import canonical as fx
from tests.test_api import Person

DAY = Day(fx.START.date(), "Asia/Dubai")
JPEG = base64.b64encode(b"\xff\xd8\xff\xe0" + bytes(200)).decode()
BODY = {"media_type": "image/jpeg", "data": JPEG}


def fact(field, value, quote=""):
    return PhotoFact(field=field, value=value, quote=quote)


PANELS = PhotoItem(
    title="Plywood panels",
    facts=[fact("category", "DISPLAY_PANEL_NONSTRUCTURAL"), fact("material", "PLYWOOD"), fact("quantity", "6")],
    concerns=["hidden"],
)
STOOLS = PhotoItem(title="Black stools", facts=[fact("quantity", "4"), fact("condition", "GOOD")], concerns=[])

NOTE = (
    "Panels are plywood, 1200 x 600 x 18 mm, 12 kg each, 400 litres and 1.2 m long when packed. "
    "AED 80 for all 8, ready at 18:45, collect before 21:45"
)
WAITED_FOR = [
    fact("category", "DISPLAY_PANEL_NONSTRUCTURAL"),
    fact("condition", "GOOD"),
    fact("branding", "UNBRANDED"),
    fact("material", "PLYWOOD", "Panels are plywood"),
    fact("quantity", "8", "all 8"),
    fact("length_mm", "1200", "1200 x 600 x 18 mm"),
    fact("width_mm", "600", "1200 x 600 x 18 mm"),
    fact("height_mm", "18", "1200 x 600 x 18 mm"),
    fact("unit_mass_g", "12000", "12 kg each"),
    fact("packed_volume_l", "400", "400 litres"),
    fact("max_packed_length_mm", "1200", "1.2 m long when packed"),
    fact("asking_price_fils", "8000", "AED 80 for all 8"),
    fact("ready_from", "18:45", "ready at 18:45"),
    fact("available_until", "21:45", "collect before 21:45"),
]


class Model:
    name = "live:test-model"

    def __init__(self, *items):
        self.answer, self.asked = PhotoReading(items=list(items)), []

    def ask(self, schema, system, content):
        self.asked.append(content)
        return self.answer


def only(item, note=""):
    (found,) = photo.read("image/jpeg", JPEG, note, DAY, Model(item))
    return found.draft


def test_what_is_seen_is_marked_and_the_rest_is_asked():
    draft = only(PANELS)
    assert draft.fields["quantity"] == {"value": 6, "span": None, "start": None, "end": None, "status": "seen"}
    assert draft.questions[0].startswith("Some items may be hidden")
    assert "How many are there?" not in draft.questions
    assert "How much does one weigh, in kg?" in draft.questions


def test_sizes_weights_and_prices_are_never_taken_from_a_photo():
    guesses = [fact("unit_mass_g", "12000"), fact("asking_price_fils", "8000"), fact("ready_from", "19:00")]
    draft = only(PhotoItem(title="Panels", facts=guesses, concerns=[]))
    assert all(f["status"] == "missing" for f in draft.fields.values())


def test_a_note_gives_the_facts_that_cannot_be_seen():
    facts = [*PANELS.facts, fact("unit_mass_g", "12000", "12 kg each"), fact("length_mm", "900", "90 cm")]
    draft = only(PhotoItem(title="Panels", facts=facts, concerns=[]), "They weigh 12 kg each")
    assert draft.fields["unit_mass_g"]["value"] == 12_000 and draft.fields["unit_mass_g"]["span"] == "12 kg each"
    # The note does not say 90 cm, so that quote was made up.
    assert draft.fields["length_mm"]["status"] == "missing"


def test_a_note_that_contradicts_the_photo_becomes_a_question():
    facts = [fact("quantity", "6"), fact("quantity", "8", "8 panels")]
    draft = only(PhotoItem(title="Panels", facts=facts, concerns=[]), "8 panels")
    assert draft.fields["quantity"]["status"] == "conflict" and draft.fields["quantity"]["value"] is None
    assert "The note and the photo do not agree on the number of items. Which is right?" in draft.questions


def test_nonsense_from_the_model_is_dropped():
    facts = [fact("quantity", "many"), fact("material", "GOLD"), fact("release_confirmed", "true")]
    draft = only(PhotoItem(title="  Panels \n now ", facts=facts, concerns=["call me"]))
    assert all(f["value"] is None for f in draft.fields.values()) and "release_confirmed" not in draft.fields
    found = photo.read("image/jpeg", JPEG, "", DAY, Model(*[PANELS] * 9))
    assert len(found) == photo.MAX_ITEMS


@pytest.fixture
def sign_in(op_id):
    from app.main import app

    limits.forget()
    client = TestClient(app, raise_server_exceptions=False)
    return lambda handle: Person(client, op_id, handle)


@pytest.fixture
def model(monkeypatch):
    seen = Model(PANELS, STOOLS)
    monkeypatch.setattr(photo, "metered", lambda kind, use, worked: use(seen))
    monkeypatch.setattr(get_settings(), "llm_mode", "live")
    return seen


def test_each_kind_of_item_becomes_its_own_draft(demo, sign_in, model):
    supplier = sign_in("supplier-a")
    path = f"/operations/{demo.op_id}/photos"
    first = supplier.post(path, BODY, status=201, **{"idempotency-key": "the-same-photo"})
    again = supplier.post(path, BODY, status=201, **{"idempotency-key": "the-same-photo"})
    assert again == {**first, "repeated": True} and len(model.asked) == 1

    drafts = [x for x in supplier.snapshot()["lots"] if x["state"] == "DRAFT" and x["submission"]]
    assert [x["title"] for x in drafts] == ["Plywood panels", "Black stools"]
    assert all(x["submission"]["from_photo"] and x["quantity"] is None for x in drafts)
    event = sign_in("coordinator").get(f"/operations/{demo.op_id}/events")[-1]
    assert (event["type"], event["actor_kind"]) == ("PHOTO_READ", "agent")


def test_photo_drafts_are_not_planned(demo, sign_in, model):
    demo.activate()
    sign_in("supplier-a").post(f"/operations/{demo.op_id}/photos", BODY, status=201)
    demo.work()
    drafts = [x for x in sign_in("coordinator").snapshot()["lots"] if x["title"] == "Plywood panels"]
    assert [x["state"] for x in drafts] == ["DRAFT"]


def test_a_photo_fills_the_gap_when_another_supplier_drops_out(demo, sign_in, model):
    demo.run_to_booked()
    demo.cancel("supplier-a", "P", "the crew already threw them away")
    assert demo.demand("A").state == "VERIFIED_OPEN"

    model.answer = PhotoReading(items=[PhotoItem(title="Plywood panels", facts=WAITED_FOR, concerns=[])])
    supplier = sign_in("supplier-b")
    supplier.post(f"/operations/{demo.op_id}/photos", {**BODY, "note": NOTE}, status=201)
    (lot,) = [x for x in supplier.snapshot()["lots"] if x["state"] == "DRAFT"]
    read = {k: f["value"] for k, f in lot["submission"]["fields"].items()}
    assert None not in read.values()
    checked = {"title": lot["title"], "release_confirmed": True, "nonstructural_attested": True}
    facts = {**read, **checked, "nonhazardous_attested": True, "powered": False, "brand_release_confirmed": False}
    supplier.post(f"/lots/{lot['id']}/confirm", {"version": lot["version"], "facts": facts})
    demo.work()

    offer = demo.offer(lot["code"])
    assert (offer.state, offer.terms["need"], offer.mass_g) == ("PENDING_ACCEPTANCES", "A", 96_000)
    for handle in ("supplier-b", "recipient-a", "dispatcher"):
        demo.decide(handle, offer)
    demo.work()
    assert demo.offer(lot["code"]).state == "COMMITTED"


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({**BODY, "data": base64.b64encode(bytes(200)).decode()}, 422, "NOT_AN_IMAGE"),
        ({**BODY, "media_type": "image/png"}, 422, "NOT_AN_IMAGE"),
        ({**BODY, "data": "%" * 200}, 422, "NOT_AN_IMAGE"),
        ({**BODY, "media_type": "image/svg+xml"}, 422, "VALIDATION_FAILED"),
        ({**BODY, "data": "A" * 2_500_001}, 422, "VALIDATION_FAILED"),
    ],
    ids=["not an image", "another type", "not base64", "type not allowed", "too large"],
)
def test_other_files_are_refused_before_anyone_pays(demo, sign_in, model, body, status, code):
    answer = sign_in("supplier-a").post(f"/operations/{demo.op_id}/photos", body, status=status)
    assert answer["code"] == code and model.asked == []


@pytest.mark.parametrize("trouble", ["recipient", "no model", "day", "broken", "empty"])
def test_every_refusal_says_what_to_do(demo, sign_in, model, monkeypatch, trouble):
    who, wanted = "supplier-a", {
        "recipient": (403, "ROLE_NOT_ALLOWED"),
        "no model": (409, "NO_MODEL"),
        "day": (429, "MODEL_LIMIT_REACHED"),
        "broken": (409, "PHOTO_NOT_READ"),
        "empty": (422, "NOTHING_FOUND"),
    }[trouble]  # fmt: skip

    def used_up(*_):
        raise extraction.DayUsedUp

    if trouble == "recipient":
        who = "recipient-a"
    elif trouble == "no model":
        monkeypatch.setattr(get_settings(), "llm_mode", "fixture")
    elif trouble == "day":
        monkeypatch.setattr(photo, "metered", used_up)
    elif trouble == "broken":
        monkeypatch.setattr(photo, "metered", lambda *_: None)
    else:
        model.answer = PhotoReading(items=[])
    answer = sign_in(who).post(f"/operations/{demo.op_id}/photos", BODY, status=wanted[0])
    assert answer["code"] == wanted[1]
