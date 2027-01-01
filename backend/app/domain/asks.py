"""When no trip works, the agent may ask one person for one small change. They decide, and a no is final."""

import uuid
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain import changes, messages
from app.domain.context import Ctx
from app.domain.enums import AskState, Role, TaskType
from app.domain.errors import Conflict, NotFound
from app.persistence.models import Ask, CarrierSlot, Demand, MaterialLot, Organization
from app.planner.gap import Gap

# One question at a time, and not one after the other until someone gives in.
MAX_PER_LOT = 3
# What the agent asks for, in the words of the person who is asked.
WISHES = {
    "asking_price_fils": "you take {after} instead of {before} for the lot",
    "ready_from": "it is ready from {after} instead of {before}",
    "available_until": "it can wait until {after} instead of {before}",
    "quote_fils": "you drive it for {after} instead of {before}",
    "max_landed_cost_fils": "you pay {after} with delivery instead of at most {before}",
    "receive_from": "you can receive from {after} instead of {before}",
    "receive_until": "you can receive until {after} instead of {before}",
}


@dataclass(frozen=True)
class Asked:
    """Lot, organisation and fact of every question so far."""

    answered: frozenset[tuple[str, str, str]]
    waiting: frozenset[tuple[str, str, str]]
    # Lots about which enough people were asked.
    enough: frozenset[str]


def so_far(session: Session, operation_id: uuid.UUID) -> Asked:
    rows = session.scalars(select(Ask).where(Ask.operation_id == operation_id)).all()

    def keys(*states: AskState) -> frozenset[tuple[str, str, str]]:
        return frozenset((str(a.lot_id), str(a.org_id), a.changes[0]["field"]) for a in rows if a.state in states)

    waiting = keys(AskState.OPEN)
    times = Counter(str(a.lot_id) for a in rows)
    return Asked(
        answered=keys(AskState.AGREED, AskState.REFUSED, AskState.LAPSED),
        waiting=waiting,
        enough=frozenset(lot for lot, n in times.items() if n >= MAX_PER_LOT) - {key[0] for key in waiting},
    )


def _row(ctx: Ctx, ask: Ask) -> MaterialLot | Demand | CarrierSlot:
    model, id_ = {
        Role.SUPPLIER: (MaterialLot, ask.lot_id),
        Role.RECIPIENT: (Demand, ask.demand_id),
        Role.CARRIER: (CarrierSlot, ask.slot_id),
    }[Role(ask.role)]
    return ctx.session.get(model, id_)


def _organization(ctx: Ctx, ask: Ask) -> str:
    return ctx.session.get(Organization, ask.org_id).name


def pursue(ctx: Ctx, gaps: Mapping[str, Gap]) -> set[uuid.UUID]:
    """Ask what is worth asking now, and take back what no longer is. Returns the lots that wait for an answer."""
    waiting: set[uuid.UUID] = set()
    for ask in _open(ctx):
        gap = gaps.get(str(ask.lot_id))
        same = gap and gap.key == (str(ask.lot_id), str(ask.org_id), ask.changes[0]["field"])
        if same and changes.typed(gap.field, ask.changes[0]["value"]) == gap.value:
            waiting.add(ask.lot_id)
        else:
            withdraw(ctx, ask, "it is no longer needed")
    for lot_id, gap in gaps.items():
        if uuid.UUID(lot_id) not in waiting:
            waiting.add(_put(ctx, gap).lot_id)
    return waiting


def _open(ctx: Ctx) -> list[Ask]:
    query = select(Ask).where(Ask.operation_id == ctx.op.id, Ask.state == AskState.OPEN)
    return list(ctx.session.scalars(query.order_by(Ask.code)))


def _put(ctx: Ctx, gap: Gap) -> Ask:
    s, edge = ctx.session, gap.edge
    ask = Ask(
        id=uuid.uuid4(),
        operation_id=ctx.op.id,
        code=f"Q-{s.scalar(select(func.count()).where(Ask.operation_id == ctx.op.id)) + 1}",
        lot_id=uuid.UUID(gap.lot_id),
        demand_id=uuid.UUID(gap.demand_id),
        slot_id=uuid.UUID(gap.slot_id),
        org_id=uuid.UUID(gap.org_id),
        role=gap.role,
        state=AskState.OPEN,
        obstacle=gap.obstacle,
        question="",
        mass_g=edge.mass_g,
        expires_at=gap.answer_by,
        created_at=ctx.now,
    )
    change = changes.record(ctx, gap.field, getattr(_row(ctx, ask), gap.field), gap.value)
    ask.changes = [change]
    lot = s.get(MaterialLot, ask.lot_id)
    ask.question = (
        f"Nobody can take lot {lot.code} as things stand, {edge.mass_g / 1000:g} kg. One trip would work if "
        f"{WISHES[gap.field].format(**change)}: {changes.trip(ctx, edge, gap.role)}. Is that all right?"
    )
    s.add(ask)
    s.flush()
    messages.send(ctx, "ask", ask.org_id, text=ask.question, expires=ctx.local(ask.expires_at))
    ctx.emit(
        "ASK_SENT", ask,
        f"Lot {lot.code} has no trip: {gap.obstacle}. The agent asks {_organization(ctx, ask)}: "
        f"{changes.in_words(ask.changes)}?",
        lot_id=lot.id, code=ask.code,
    )  # fmt: skip
    ctx.enqueue(TaskType.EXPIRE_ASK, f"expire-ask:{ask.id}", due_at=ask.expires_at, entity_id=ask.id, priority=2)
    return ask


def withdraw(ctx: Ctx, ask: Ask, why: str) -> None:
    ask.state, ask.decided_at = AskState.WITHDRAWN, ctx.now
    messages.send(ctx, "ask_closed", ask.org_id, code=ask.code, lot=_lot_code(ctx, ask), reason=why)
    ctx.emit(
        "ASK_WITHDRAWN", ask, f"The question to {_organization(ctx, ask)} about lot {_lot_code(ctx, ask)} "
        f"was taken back: {why}", lot_id=ask.lot_id,
    )  # fmt: skip


def withdraw_all(ctx: Ctx, why: str) -> None:
    for ask in _open(ctx):
        withdraw(ctx, ask, why)


def _lot_code(ctx: Ctx, ask: Ask) -> str:
    return ctx.session.get(MaterialLot, ask.lot_id).code


def answer(ctx: Ctx, ask: Ask, yes: bool) -> Ask:
    """A yes changes only this person's own fact. Everyone still gets the whole offer to accept or refuse."""
    if ctx.actor is None or (ask.org_id, ask.role) != (ctx.actor.org_id, ctx.actor.role):
        raise NotFound("QUESTION_NOT_FOUND", "No such question")
    state = AskState.AGREED if yes else AskState.REFUSED
    if ask.state == state:
        return ask
    if ask.state != AskState.OPEN:
        raise Conflict("QUESTION_CLOSED", "This question is closed", state=ask.state)
    ctx.require_active()
    if ctx.now >= ask.expires_at:
        raise Conflict("QUESTION_CLOSED", f"This question was open until {ctx.local(ask.expires_at)}")
    ask.state, ask.decided_at, ask.decided_by = state, ctx.now, ctx.actor.user_id
    lot, what = _lot_code(ctx, ask), changes.in_words(ask.changes)
    verb = "agreed to" if yes else "said no to"
    ctx.emit(
        "ASK_AGREED" if yes else "ASK_REFUSED", ask, f"{ctx.actor.name} {verb} a change for lot {lot}: {what}",
        lot_id=ask.lot_id, code=ask.code,
    )  # fmt: skip
    if yes:
        changes.apply(ctx, Role(ask.role), _row(ctx, ask), ask.changes)
    ctx.request_replan(f"{ctx.actor.name} {verb} a change for lot {lot}", urgent=True)
    return ask


def expire(ctx: Ctx, ask: Ask) -> None:
    if ask.state != AskState.OPEN or ctx.now < ask.expires_at:
        return
    ask.state, ask.decided_at = AskState.LAPSED, ctx.now
    who, lot = _organization(ctx, ask), _lot_code(ctx, ask)
    ctx.emit(
        "ASK_LAPSED", ask, f"{who} did not answer the question about lot {lot}",
        lot_id=ask.lot_id, code=ask.code,
    )  # fmt: skip
    ctx.request_replan(f"No answer about lot {lot}")
