"""How often one visitor may do the things that cost storage or money.

Counted in memory, so addresses are never stored and a restart forgets them. The address comes from a header
that a visitor can forge, so the limits that protect the whole service do not depend on it: see
LLM_READINGS_PER_DAY and the limit on demo copies.
"""

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request

from app.domain.errors import TooMany

HOUR = 3600.0
_seen: dict[tuple[str, str], deque[float]] = defaultdict(deque)
_lock = Lock()


def visitor(request: Request) -> str:
    """The first address the proxies in front of us passed on, or the direct one."""
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def once_more(request: Request, what: str, per_hour: int, message: str) -> None:
    """Count one more use by this visitor, or refuse it."""
    now, key = time.monotonic(), (what, visitor(request))
    with _lock:
        for other in [k for k, times in _seen.items() if times and now - times[-1] > HOUR]:
            del _seen[other]
        times = _seen[key]
        while times and now - times[0] > HOUR:
            times.popleft()
        if len(times) >= per_hour:
            oldest = times[0] if times else now
            raise TooMany("TOO_MANY_REQUESTS", message, retry_after_seconds=round(HOUR - (now - oldest)))
        times.append(now)


def forget() -> None:
    """For tests."""
    with _lock:
        _seen.clear()
