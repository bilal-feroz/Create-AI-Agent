import time

from app.agent.extraction import bounded
from app.agent.extraction.draft import Day, Draft
from app.config import Settings, get_settings

LIMIT_REACHED = "The model has read its limit of messages for today, so fixed rules read this one."


def read_text(kind: str, text: str, day: Day) -> Draft:
    """Turn a message into a draft. Call this outside any database transaction."""
    settings = get_settings()
    return _read_live(kind, text, day, settings) if settings.llm_mode == "live" else bounded.read(kind, text, day)


def _read_live(kind: str, text: str, day: Day, settings: Settings) -> Draft:
    # The provider SDK takes seconds to import and fixture mode never needs it.
    from app.agent.extraction import ledger, live

    call = ledger.start(kind, settings.llm_model, settings.llm_readings_per_day)
    if call is None:
        draft = bounded.read(kind, text, day)
        draft.questions.insert(0, LIMIT_REACHED)
        return draft
    provider = live.ClaudeProvider(settings)
    started = time.perf_counter()
    draft = live.read(kind, text, day, provider)
    ledger.finish(
        call,
        ok=not draft.parser.endswith(":failed"),
        input_tokens=provider.input_tokens,
        output_tokens=provider.output_tokens,
        duration_ms=round((time.perf_counter() - started) * 1000),
    )
    return draft


__all__ = ["Day", "Draft", "read_text"]
