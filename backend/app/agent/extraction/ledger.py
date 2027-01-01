"""What the model was asked to read: how often, how long it took and how many tokens it used."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.persistence.db import unit_of_work
from app.persistence.models import ModelCall


def start(kind: str, model: str, limit: int) -> uuid.UUID | None:
    """Book one reading before paying for it. None when the last 24 hours have used up the limit."""
    with unit_of_work() as s:
        since = datetime.now(UTC) - timedelta(hours=24)
        if s.scalar(select(func.count()).where(ModelCall.created_at > since)) >= limit:
            return None
        call = ModelCall(id=uuid.uuid4(), kind=kind, model=model, outcome="STARTED")
        s.add(call)
        return call.id


def finish(call_id: uuid.UUID, *, ok: bool, input_tokens: int, output_tokens: int, duration_ms: int) -> None:
    with unit_of_work() as s:
        call = s.get(ModelCall, call_id)
        call.outcome = "READ" if ok else "FAILED"
        call.input_tokens, call.output_tokens, call.duration_ms = input_tokens, output_tokens, duration_ms
