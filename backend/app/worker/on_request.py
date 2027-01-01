"""The agent without a process of its own, for hosts that only run code while a request is open.

It works on an operation right after someone changes it, and again whenever a page of it asks for news. Due tasks
stay in the database with the same leases and retries, so a request that dies loses nothing: the next one goes on.
This only fits the simulated clock, which moves when someone moves it. Real deadlines need the worker.
"""

import logging
import uuid

from app.config import get_settings
from app.worker.runner import Worker

log = logging.getLogger("aftershow.worker")
# More than one action ever causes. The rest waits for the next request.
AT_ONCE = 50


def catch_up(operation_id: uuid.UUID) -> int:
    """Do what is due in this operation. Returns how many tasks were run."""
    if get_settings().agent_runs != "requests":
        return 0
    try:
        return Worker(f"request:{uuid.uuid4().hex[:12]}", only=operation_id).run_until_idle(AT_ONCE)
    except Exception:
        # What the person asked for is already stored. It must not look refused because the agent stumbled.
        log.exception("the agent could not run in this request")
        return 0


def tidy() -> None:
    """Delete demo copies that are older than a day."""
    if get_settings().agent_runs != "requests":
        return
    try:
        Worker().tidy()
    except Exception:
        log.exception("old demo copies could not be removed")
