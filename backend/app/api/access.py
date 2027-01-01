"""Who may do what. Every request goes through read() or write()."""

import hashlib
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import tokens
from app.api.tokens import Who
from app.config import get_settings
from app.domain.context import Actor, Ctx, active_policy, actor_in, lock_operation, operation_now
from app.domain.enums import ActorKind, Role
from app.domain.errors import Conflict, Forbidden, Invalid, NotFound, Unauthenticated
from app.persistence.db import new_session, unit_of_work
from app.persistence.models import IdempotencyRecord, Operation, User
from app.worker import on_request


def current_user(authorization: Annotated[str | None, Header()] = None) -> Who:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise Unauthenticated("NOT_SIGNED_IN", "Please sign in")
    return tokens.verify(token.strip())


CurrentUser = Annotated[Who, Depends(current_user)]


def demo_only() -> None:
    if get_settings().app_mode != "demo":
        raise NotFound("NOT_FOUND", "Not found")


def _member(session: Session, who: Who, operation_id: uuid.UUID) -> Actor:
    user = session.get(User, who.user_id)
    if user is None:
        raise Unauthenticated("INVALID_SESSION", "Please sign in again")
    if who.operation_id is not None and who.operation_id != operation_id:
        raise NotFound("OPERATION_NOT_FOUND", "No such operation")
    return actor_in(session, user, operation_id)


@dataclass(frozen=True)
class View:
    session: Session
    op: Operation
    actor: Actor

    @property
    def oversees(self) -> bool:
        return self.actor.role in (Role.COORDINATOR, Role.REVIEWER)

    def ctx(self) -> Ctx:
        """For the same checks a write uses. Nothing is stored: this session is never committed."""
        now = operation_now(self.op)
        return Ctx(
            self.session, self.op, active_policy(self.session, self.op.id), now, ActorKind.PARTICIPANT, self.actor
        )

    def require_overseer(self) -> None:
        if not self.oversees:
            raise Forbidden("ROLE_NOT_ALLOWED", "Only the coordinator or reviewer can see this")


@contextmanager
def read(who: Who, operation_id: uuid.UUID) -> Iterator[View]:
    session = new_session()
    try:
        # A page takes several queries. All of them see the same moment, also when the agent books in between.
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        actor = _member(session, who, operation_id)
        yield View(session, session.get(Operation, operation_id), actor)
    finally:
        session.close()


def operation_of(model, entity_id: uuid.UUID, label: str) -> uuid.UUID:
    """Which operation a record belongs to. Access to that operation is checked next."""
    session = new_session()
    try:
        found = session.scalar(select(model.operation_id).where(model.id == entity_id))
    finally:
        session.close()
    if found is None:
        raise NotFound(f"{label.upper()}_NOT_FOUND", f"No such {label}")
    return found


class Ack(BaseModel):
    """A write that was stored. Screens reload the current state after it."""

    id: uuid.UUID
    state: str
    code: str | None = None
    version: int | None = None
    repeated: bool = False


def ack(row) -> Ack:
    return Ack(
        id=row.id,
        state=getattr(row, "state", None) or getattr(row, "status", "OK"),
        code=getattr(row, "code", None),
        version=getattr(row, "version", None),
    )


@dataclass(frozen=True)
class _Key:
    """What makes two requests the same one."""

    key: str | None
    route: str
    digest: str

    def answered(self, session: Session, operation_id: uuid.UUID, actor: Actor) -> Ack | None:
        if self.key is None:
            return None
        before = session.scalars(
            select(IdempotencyRecord).where(
                IdempotencyRecord.operation_id == operation_id,
                IdempotencyRecord.actor_id == actor.user_id,
                IdempotencyRecord.route == self.route,
                IdempotencyRecord.key == self.key,
            )
        ).one_or_none()
        if before is None:
            return None
        if before.request_sha256 != self.digest:
            raise Conflict("IDEMPOTENCY_KEY_REUSED", "This key was already used for a different request")
        return Ack(**{**before.response, "repeated": True})


def _key_of(request: Request, body) -> _Key:
    key = request.headers.get("idempotency-key")
    if key is not None and not 8 <= len(key) <= 100:
        raise Invalid("BAD_IDEMPOTENCY_KEY", "Idempotency-Key must be 8 to 100 characters")
    content = body.model_dump(mode="json") if isinstance(body, BaseModel) else body
    digest = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    return _Key(key, f"{request.method} {request.url.path}", digest)


def answered_before(request: Request, view: View, body) -> Ack | None:
    """The stored answer to this request. Ask before doing anything slow or paid for it."""
    return _key_of(request, body).answered(view.session, view.op.id, view.actor)


def write(request: Request, who: Who, operation_id: uuid.UUID, body, action: Callable[[Ctx], object]) -> Ack:
    """Store one action, then let the agent react to it if it has no process of its own."""
    result = _store(request, who, operation_id, body, action)
    on_request.catch_up(operation_id)
    return result


def _store(request: Request, who: Who, operation_id: uuid.UUID, body, action: Callable[[Ctx], object]) -> Ack:
    """Run one action in one transaction. Repeating a request with the same key returns the first answer."""
    asked = _key_of(request, body)
    with unit_of_work() as session:
        actor = _member(session, who, operation_id)
        kind = ActorKind.REVIEW if actor.role == Role.REVIEWER else ActorKind.PARTICIPANT
        ctx = lock_operation(session, operation_id, kind=kind, actor=actor)
        if before := asked.answered(session, operation_id, actor):
            return before
        row = action(ctx)
        session.flush()
        result = ack(row)
        if asked.key:
            session.add(
                IdempotencyRecord(
                    id=uuid.uuid4(),
                    operation_id=operation_id,
                    actor_id=actor.user_id,
                    route=asked.route,
                    key=asked.key,
                    request_sha256=asked.digest,
                    response=result.model_dump(mode="json"),
                )
            )
        return result
