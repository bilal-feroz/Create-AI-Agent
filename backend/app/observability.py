"""One id follows a request from the browser through its events, tasks and log lines."""

import json
import logging
import uuid
from contextvars import ContextVar

correlation_id: ContextVar[uuid.UUID | None] = ContextVar("correlation_id", default=None)


def current_correlation_id() -> uuid.UUID:
    return correlation_id.get() or uuid.uuid4()


class JsonLines(logging.Formatter):
    """Structured logs. Message text, tokens and handover codes are never logged."""

    FIELDS = ("event", "task", "type", "status", "method", "path", "ms", "code", "attempt")

    def format(self, record: logging.LogRecord) -> str:
        line = {
            "at": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if correlation_id.get():
            line["correlation_id"] = str(correlation_id.get())
        line |= {k: getattr(record, k) for k in self.FIELDS if hasattr(record, k)}
        if record.exc_info:
            line["error"] = self.formatException(record.exc_info)
        return json.dumps(line, default=str)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLines())
    logging.basicConfig(level=level, handlers=[handler], force=True)
