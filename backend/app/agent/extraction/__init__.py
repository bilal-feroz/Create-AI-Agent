import time
from collections.abc import Callable
from typing import TYPE_CHECKING

from app.agent.extraction import bounded
from app.agent.extraction.draft import Day, Draft
from app.config import get_settings

if TYPE_CHECKING:
    from app.agent.extraction.provider import ClaudeProvider

LIMIT_REACHED = "The model has read its limit of messages for today, so fixed rules read this one."


class DayUsedUp(Exception):
    """The model has read as much in the last 24 hours as the settings allow."""


def metered[Result](
    kind: str, use: Callable[["ClaudeProvider"], Result], worked: Callable[[Result], bool]
) -> Result:
    """Book one reading, run it and note what it used. Call this outside any database transaction."""
    # The provider SDK takes seconds to import and fixture mode never needs it.
    from app.agent.extraction import ledger
    from app.agent.extraction.provider import ClaudeProvider

    settings = get_settings()
    call = ledger.start(kind, settings.llm_model, settings.llm_readings_per_day)
    if call is None:
        raise DayUsedUp
    provider = ClaudeProvider(settings)
    started = time.perf_counter()
    result = use(provider)
    ledger.finish(
        call,
        ok=worked(result),
        input_tokens=provider.input_tokens,
        output_tokens=provider.output_tokens,
        duration_ms=round((time.perf_counter() - started) * 1000),
    )
    return result


def read_text(kind: str, text: str, day: Day) -> Draft:
    """Turn a message into a draft. Call this outside any database transaction."""
    if get_settings().llm_mode != "live":
        return bounded.read(kind, text, day)
    from app.agent.extraction import live

    try:
        return metered(kind, lambda p: live.read(kind, text, day, p), lambda d: not d.parser.endswith(":failed"))
    except DayUsedUp:
        draft = bounded.read(kind, text, day)
        draft.questions.insert(0, LIMIT_REACHED)
        return draft


__all__ = ["Day", "DayUsedUp", "Draft", "metered", "read_text"]
