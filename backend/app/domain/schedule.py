"""What happens next on the operation clock. Lets the demo clock jump to the next real moment."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.enums import ShipmentState, TaskState, TaskType
from app.persistence.models import Ask, Offer, Operation, OutboxTask, Shipment

LABELS = {
    TaskType.EXPIRE_OFFER: "Unanswered offers expire",
    TaskType.REMIND_ACCEPTANCES: "Reminders go out",
    TaskType.EXPIRE_ASK: "The agent stops waiting for an answer",
    TaskType.CHECK_PICKUP: "Latest safe pickup passes",
    TaskType.CHECK_RECEIPT: "Missing receipts are chased",
    TaskType.CLOSE_CLEARANCE: "Clearance closes",
}


@dataclass(frozen=True)
class NextDue:
    at: datetime
    label: str


def next_due(session: Session, op: Operation, now: datetime) -> NextDue | None:
    due = [
        NextDue(t.due_at, LABELS.get(TaskType(t.type), "Agent task"))
        for t in session.scalars(
            select(OutboxTask).where(
                OutboxTask.operation_id == op.id, OutboxTask.state == TaskState.PENDING, OutboxTask.due_at > now
            )
        )
        if _still_matters(session, op, t)
    ]
    trips = session.execute(
        select(Shipment, Offer).join(Offer, Offer.id == Shipment.offer_id).where(Shipment.operation_id == op.id)
    )
    for shipment, offer in trips:
        lot = offer.terms["lot"]
        if shipment.state == ShipmentState.READY_FOR_PICKUP and offer.pickup_end > now:
            due.append(NextDue(offer.pickup_end, f"Lot {lot} finishes loading"))
        elif shipment.state == ShipmentState.IN_CUSTODY and offer.delivery_end > now:
            due.append(NextDue(offer.delivery_end, f"Lot {lot} finishes unloading"))
    return min(due, key=lambda d: d.at, default=None)


def _still_matters(session: Session, op: Operation, task: OutboxTask) -> bool:
    """Skip timers for offers and shipments that were already settled, and for an old closing time."""
    if task.type == TaskType.CLOSE_CLEARANCE:
        return task.due_at == op.clearance_deadline
    if task.type in (TaskType.EXPIRE_OFFER, TaskType.REMIND_ACCEPTANCES):
        return session.get(Offer, task.entity_id).state == "PENDING_ACCEPTANCES"
    if task.type == TaskType.EXPIRE_ASK:
        return session.get(Ask, task.entity_id).state == "OPEN"
    if task.type == TaskType.CHECK_PICKUP:
        return session.get(Shipment, task.entity_id).state == ShipmentState.READY_FOR_PICKUP
    if task.type == TaskType.CHECK_RECEIPT:
        state = session.get(Shipment, task.entity_id).state
        return state in (ShipmentState.IN_CUSTODY, ShipmentState.DELIVERED_PENDING_RECEIPT)
    return True
