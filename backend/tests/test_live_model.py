"""The live reader without the live model: what is sent, what is counted, and when it stops spending."""

import json

import anthropic
import httpx2
import pytest

from app.agent.extraction import LIMIT_REACHED, bounded, check, live, provider, read_text
from app.agent.extraction.draft import Day
from app.config import Settings, get_settings
from app.fixtures import canonical as fx
from app.fixtures.examples import EXAMPLES
from app.persistence.db import unit_of_work
from app.persistence.models import ModelCall

DAY = Day(fx.START.date(), "Asia/Dubai")
TEXT = "8 plywood panels"
FACTS = {"facts": [{"field": "quantity", "value": "8", "quote": "8 plywood panels"}]}


@pytest.fixture
def model(monkeypatch):
    """A stand-in server behind the real client library. Returns the requests it got."""
    seen = []
    state = {"stop_reason": "end_turn", "text": json.dumps(FACTS), "model": "claude-sonnet-5-6"}

    def answer(request: httpx2.Request) -> httpx2.Response:
        seen.append({"headers": request.headers, "body": json.loads(request.content)})
        body = {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": state["model"],
            "content": [{"type": "text", "text": state["text"]}],
            "stop_reason": state["stop_reason"],
            "stop_sequence": None,
            "usage": {"input_tokens": 900, "output_tokens": 120},
        }
        return httpx2.Response(200, json=body)

    real = anthropic.Anthropic

    def client(**kwargs):
        return real(**kwargs, http_client=httpx2.Client(transport=httpx2.MockTransport(answer)))

    monkeypatch.setattr(provider.anthropic, "Anthropic", client)
    monkeypatch.setattr(get_settings(), "llm_mode", "live")
    monkeypatch.setattr(get_settings(), "llm_api_key", "test-key")
    seen_state = type("Model", (), {"requests": seen, "set": staticmethod(state.update)})
    return seen_state


@pytest.fixture
def empty_ledger(database):
    with unit_of_work() as s:
        s.query(ModelCall).delete()


def calls():
    with unit_of_work() as s:
        return s.query(ModelCall).order_by(ModelCall.created_at).all()


def test_the_request_asks_for_our_schema_and_a_fallback(model):
    draft = live.read("lot", TEXT, DAY, live.ClaudeProvider(Settings(llm_api_key="test-key")))
    assert draft.fields["quantity"]["value"] == 8
    sent = model.requests[0]
    assert sent["body"]["model"] == "claude-sonnet-5-6" and sent["body"]["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in sent["headers"]["anthropic-beta"]
    assert sent["body"]["output_config"]["effort"] == "high"
    assert sent["body"]["output_config"]["format"]["schema"]["required"] == ["facts"]
    assert TEXT in sent["body"]["messages"][0]["content"]


def test_the_label_names_the_model_that_really_answered(model):
    model.set(model="claude-opus-4-8")
    draft = live.read("lot", TEXT, DAY, live.ClaudeProvider(Settings(llm_api_key="test-key")))
    assert draft.parser == "live:claude-opus-4-8"


@pytest.mark.parametrize("reason", ["refusal", "max_tokens"])
def test_an_unusable_answer_is_paid_for_but_never_used(model, empty_ledger, reason):
    model.set(stop_reason=reason)
    draft = read_text("lot", TEXT, DAY)
    assert draft.parser.endswith(":failed") and draft.fields["quantity"]["value"] is None
    (call,) = calls()
    assert (call.outcome, call.input_tokens, call.output_tokens) == ("FAILED", 900, 120)


@pytest.mark.parametrize("answer", [{"text": "{"}, {"stop_reason": "schema_enforcement_failed"}], ids=str)
def test_a_broken_answer_is_tried_once_more_and_both_are_counted(model, empty_ledger, answer):
    model.set(**answer)
    assert read_text("lot", TEXT, DAY).parser.endswith(":failed")
    (call,) = calls()
    assert (len(model.requests), call.input_tokens, call.output_tokens) == (2, 1800, 240)


def test_every_reading_is_booked_without_the_text(model, empty_ledger):
    assert read_text("lot", TEXT, DAY).parser == "live:claude-sonnet-5-6"
    (call,) = calls()
    assert (call.kind, call.model, call.outcome) == ("lot", "claude-sonnet-5-6", "READ")
    assert (call.input_tokens, call.output_tokens) == (900, 120) and call.duration_ms >= 0
    assert set(ModelCall.__table__.columns.keys()) == {
        "id", "created_at", "kind", "model", "outcome", "input_tokens", "output_tokens", "duration_ms",
    }  # fmt: skip


def test_fixed_rules_take_over_when_the_day_is_used_up(model, empty_ledger, monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_readings_per_day", 1)
    read_text("lot", TEXT, DAY)
    draft = read_text("lot", TEXT, DAY)
    assert len(model.requests) == 1 and len(calls()) == 1
    assert draft.parser == "fixture" and draft.questions[0] == LIMIT_REACHED
    assert draft.fields["quantity"]["value"] == 8


@pytest.mark.parametrize(("example", "expected"), EXAMPLES, ids=lambda x: getattr(x, "title", ""))
def test_fixed_rules_read_the_examples_and_ask_for_the_rest(example, expected):
    draft = bounded.read(example.kind, example.text, DAY)
    missed = {k for k, v in expected.items() if draft.fields[k]["value"] is None}
    wrong = {k for k, v in expected.items() if draft.fields[k]["value"] not in (None, v)}
    assert not wrong
    assert missed == ({"packed_volume_l", "max_packed_length_mm"} if example.kind == "lot" else {"tolerance_mm"})
    assert draft.language == example.language


def test_the_check_command_compares_the_model_with_the_examples(model, capsys):
    with pytest.raises(SystemExit) as end:
        check.main([])
    out = capsys.readouterr().out
    assert end.value.code == 0 and len(model.requests) == len(check.MESSAGES)
    # 900 tokens in and 120 out cost USD 0.0030 each time.
    assert f"USD {0.003 * len(check.MESSAGES):.4f} together" in out
    # The stand-in always quotes "8 plywood panels", which none of the messages says.
    assert "0 made up" in out and f"all {1} times" in out


def test_without_a_key_or_a_sign_in_the_form_stays_usable(model, empty_ledger, monkeypatch, tmp_path):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    for name in ("HOME", "USERPROFILE", "APPDATA", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setattr(get_settings(), "llm_api_key", "")
    draft = read_text("lot", TEXT, DAY)
    assert draft.parser.endswith(":failed") and "fill in the form" in draft.questions[0]
    assert model.requests == []
