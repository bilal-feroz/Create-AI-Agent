from app.agent.extraction import bounded
from app.agent.extraction.draft import Day, Draft
from app.config import get_settings


def read_text(kind: str, text: str, day: Day) -> Draft:
    """Turn a message into a draft. Call this outside any database transaction."""
    settings = get_settings()
    if settings.llm_mode == "live":
        # The provider SDK takes seconds to import and fixture mode never needs it.
        from app.agent.extraction import live

        return live.read(kind, text, day, live.ClaudeProvider(settings))
    return bounded.read(kind, text, day)


__all__ = ["Day", "Draft", "read_text"]
