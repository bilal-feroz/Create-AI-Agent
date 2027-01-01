"""Builds the current state of one operation, cut down to what the viewer may see."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, func, select

from app.agent.snapshot import build_snapshot
from app.api import schemas as v
from app.api.access import View
from app.config import get_settings
from app.domain import asks, changes, metrics, schedule
from app.domain.codes import handover_code
from app.domain.context import operation_now
from app.domain.enums import (
    ACTIVE_HOLDS,
    AskState,
    LotState,
    OfferState,
    OperationState,
    ProposalKind,
    ProposalState,
    Role,
    ShipmentState,
    TaskState,
)
from app.domain.offers import OPEN
from app.domain.resolution import NEEDS_DISPOSITION
from app.persistence import models as m
from app.planner import backup

OPEN_OR_BOOKED = (*OPEN, OfferState.COMMITTED)
WORKER_TIMEOUT = 10


def system_view(session, operation_id: uuid.UUID | None = None) -> v.SystemView:
    settings = get_settings()
    # Inside the requests there is no process that could be down.
    own_process = settings.agent_runs == "worker"
    seen = session.scalar(select(func.max(m.WorkerHeartbeat.seen_at))) if own_process else None
    ago = (datetime.now(UTC) - seen).total_seconds() if seen else None

    clock = func.coalesce(m.Operation.simulated_now, func.now())
    due = and_(m.OutboxTask.state.in_((TaskState.PENDING, TaskState.LEASED)), m.OutboxTask.due_at <= clock)
    counts = select(
        func.count().filter(due), func.count().filter(m.OutboxTask.state == TaskState.FAILED)
    ).join_from(m.OutboxTask, m.Operation)
    if operation_id:
        counts = counts.where(m.Operation.id == operation_id)
    waiting, failed = session.execute(counts).one()
    live = settings.llm_mode == "live"
    return v.SystemView(
        app_mode=settings.app_mode,
        agent_runs=settings.agent_runs,
        llm_mode=settings.llm_mode,
        llm_model=settings.llm_model if live else None,
        worker_alive=not own_process or (ago is not None and ago < WORKER_TIMEOUT),
        worker_seen_seconds_ago=round(ago, 1) if ago is not None else None,
        tasks_waiting=waiting,
        tasks_failed=failed,
    )


def tag_of(op: m.Operation, system: v.SystemView) -> str | None:
    """Stays the same as long as a snapshot would. None when the time itself moves it.

    Every stored change adds a line to the history, and that counts up the version of the operation.
    """
    if op.clock_mode != "simulated":
        return None
    parts = (op.created_at, op.version, system.model_dump_json(exclude={"worker_seen_seconds_ago"}))
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:16]


class SnapshotBuilder:
    def __init__(self, view: View):
        self.s, self.op, self.actor, self.oversees = view.session, view.op, view.actor, view.oversees
        self.now = operation_now(view.op)
        self.org = view.actor.org_id
        self.role = view.actor.role

        def rows(model, *order):
            return self.s.scalars(select(model).where(model.operation_id == self.op.id).order_by(*order)).all()

        self.lots = {x.id: x for x in rows(m.MaterialLot, m.MaterialLot.code)}
        self.demands = {x.id: x for x in rows(m.Demand, m.Demand.code)}
        self.slots = {x.id: x for x in rows(m.CarrierSlot, m.CarrierSlot.code)}
        self.offers = {x.id: x for x in rows(m.Offer, func.length(m.Offer.code), m.Offer.code)}
        self.shipments = {x.id: x for x in rows(m.Shipment, m.Shipment.created_at, m.Shipment.id)}
        self.holds = rows(m.Hold)
        self.submissions = {x.id: x for x in rows(m.RawSubmission)}
        self.members = {x.user_id: x.user for x in rows(m.Membership)}
        self.orgs = {u.organization_id: u.organization.name for u in self.members.values()}
        self.approvals: dict[uuid.UUID, dict[str, m.Acceptance]] = {}
        for a in self.s.scalars(select(m.Acceptance).where(m.Acceptance.offer_id.in_(self.offers))):
            self.approvals.setdefault(a.offer_id, {})[a.role] = a
        self.evidence: dict[uuid.UUID, list[m.Evidence]] = {}
        for e in rows(m.Evidence, m.Evidence.recorded_at):
            self.evidence.setdefault(e.shipment_id, []).append(e)
        self.latest: dict[uuid.UUID, m.Offer] = {o.lot_id: o for o in self.offers.values()}
        self.asks = rows(m.Ask, m.Ask.created_at, func.length(m.Ask.code), m.Ask.code)
        self.ctx = view.ctx()
        self.policy = self.ctx.policy

    def name(self, user_id: uuid.UUID | None) -> str | None:
        user = self.members.get(user_id)
        return user.display_name if user else None

    # Who may see a record

    def mine_lot(self, lot: m.MaterialLot) -> bool:
        return self.oversees or (self.role == Role.SUPPLIER and lot.supplier_org_id == self.org)

    def mine_demand(self, demand: m.Demand) -> bool:
        return self.oversees or (self.role == Role.RECIPIENT and demand.recipient_org_id == self.org)

    def mine_slot(self, slot: m.CarrierSlot) -> bool:
        return self.oversees or (self.role == Role.CARRIER and slot.carrier_org_id == self.org)

    def mine_offer(self, offer: m.Offer) -> bool:
        return (
            self.mine_lot(self.lots[offer.lot_id])
            or self.mine_demand(self.demands[offer.demand_id])
            or self.mine_slot(self.slots[offer.slot_id])
        )

    # Records

    def submission(self, submission_id: uuid.UUID | None) -> v.SubmissionView | None:
        row = self.submissions.get(submission_id)
        return submission_view(row) if row else None

    def next_step(self, lot: m.MaterialLot) -> str:
        offer = self.latest.get(lot.id)
        if lot.state == LotState.HELD and offer:
            waiting = [a.role for a in self.offer_approvals(offer) if a.decision is None]
            return f"Waiting for {', '.join(waiting)}" if waiting else "Booking"
        shipment = next((x for x in self.shipments.values() if offer and x.offer_id == offer.id), None)
        done = {(e.step, e.role) for e in self.evidence.get(shipment.id, [])} if shipment else set()
        if lot.state == LotState.RESERVED:
            sides = [r for r in ("supplier", "carrier") if ("pickup", r) not in done]
            return f"Pickup to be confirmed by {' and '.join(sides)}"
        if lot.state in (LotState.PICKED_UP, LotState.DELIVERED_RECEIPT_PENDING):
            sides = [r for r in ("carrier", "recipient") if ("delivery", r) not in done]
            return f"Delivery to be confirmed by {' and '.join(sides)}"
        asked = next((a for a in self.asks if a.lot_id == lot.id and a.state == AskState.OPEN), None)
        if asked and lot.state == LotState.ELIGIBLE_AVAILABLE:
            return f"Waiting for {self.orgs.get(asked.org_id, asked.role)} to answer a question"
        return {
            LotState.DRAFT: "Supplier has to review and confirm the facts",
            LotState.REVIEW_REQUIRED: "Supplier has to add missing facts",
            LotState.ELIGIBLE_AVAILABLE: "No safe option yet"
            if self.op.state != "DRAFT"
            else "Ready for planning",
            LotState.REUSE_INTENT_VERIFIED: "Done. Installation can still be confirmed",
            LotState.REUSE_INSTALLED_VERIFIED: "Done and installed",
            LotState.EXCEPTION: "A person has to settle the dispute",
            LotState.EXCLUDED: "Not allowed in this operation",
            LotState.WITHDRAWN: "Withdrawn by the supplier",
            LotState.UNPLACED_AT_CLOSE: "Record what happened to it"
            if lot.disposition is None
            else "Outcome recorded",
        }[LotState(lot.state)]

    @staticmethod
    def shared(row, view: type) -> dict:
        """Columns the view and the record have in common."""
        return {k: getattr(row, k) for k in view.model_fields if hasattr(type(row), k)}

    def lot(self, lot: m.MaterialLot) -> v.LotView:
        offer = self.latest.get(lot.id)
        current = offer is not None and offer.state in (*OPEN_OR_BOOKED, OfferState.COMPLETED)
        changed = {
            "supplier": self.orgs.get(lot.supplier_org_id, ""),
            "confirmed_by": self.name(lot.confirmed_by),
            "mass_g": metrics.mass(lot) or None,
            "blocked_by": lot.block_reasons,
            "offer_id": offer.id if current else None,
            "next_step": self.next_step(lot),
            "submission": self.submission(lot.submission_id),
        }
        return v.LotView(**{**self.shared(lot, v.LotView), **changed})

    def demand(self, demand: m.Demand) -> v.DemandView:
        return v.DemandView(
            **self.shared(demand, v.DemandView),
            recipient=self.orgs.get(demand.recipient_org_id, ""),
            status=metrics.need_status(demand),
            submission=self.submission(demand.submission_id),
        )

    def slot(self, slot: m.CarrierSlot) -> v.SlotView:
        hold = next((h for h in self.holds if h.slot_id == slot.id and h.state in ACTIVE_HOLDS), None)
        changed = {
            "vehicle": slot.vehicle.code,
            "carrier": self.orgs.get(slot.carrier_org_id, ""),
            "held_by": self.offers[hold.offer_id].code if hold else None,
        }
        return v.SlotView(**{**self.shared(slot, v.SlotView), **changed})

    def offer_approvals(self, offer: m.Offer) -> list[v.ApprovalView]:
        roles = [Role.SUPPLIER, Role.RECIPIENT, Role.CARRIER, *([Role.REVIEWER] if offer.needs_review else [])]
        out = []
        for role in roles:
            a = self.approvals.get(offer.id, {}).get(role)
            out.append(
                v.ApprovalView(
                    role=role,
                    decision=a.decision if a else None,
                    by=self.name(a.actor_id) if a and self.oversees else None,
                    at=a.decided_at if a else None,
                    reason=a.reason if a and (self.oversees or a.role == self.role) else None,
                )
            )
        return out

    def offer(self, offer: m.Offer) -> v.OfferView:
        lot, slot = self.lots[offer.lot_id], self.slots[offer.slot_id]
        sees_all_money = self.oversees or self.role == Role.RECIPIENT
        party = self.role in (Role.SUPPLIER, Role.RECIPIENT, Role.CARRIER)
        asked = party or (self.role == Role.REVIEWER and offer.needs_review)
        waiting = offer.state == OfferState.PENDING_ACCEPTANCES and self.now < offer.expires_at
        shipment = next((x for x in self.shipments.values() if x.offer_id == offer.id), None)
        untouched = shipment is None or (
            shipment.state == ShipmentState.READY_FOR_PICKUP and not self.evidence.get(shipment.id)
        )
        before = self.offers.get(offer.supersedes_id)
        changed = {
            "lot": lot.code,
            "item": offer.terms["item"],
            "need": offer.terms["need"],
            "destination": offer.terms["destination"],
            "slot": slot.code,
            "vehicle": slot.vehicle.code,
            "gate": offer.terms["gate"],
            "supersedes": before.code if before else None,
            "procurement_reference": offer.terms["procurement_reference"] if sees_all_money else None,
            "lot_price_fils": offer.lot_price_fils if sees_all_money or self.role == Role.SUPPLIER else None,
            "carrier_quote_fils": offer.carrier_quote_fils
            if sees_all_money or self.role == Role.CARRIER
            else None,
            "landed_cost_fils": offer.landed_cost_fils if sees_all_money else None,
            "approvals": self.offer_approvals(offer),
            "can_answer": asked and waiting and self.role not in self.approvals.get(offer.id, {}),
            "can_cancel": party and offer.state in OPEN_OR_BOOKED and untouched,
        }
        return v.OfferView(**{**self.shared(offer, v.OfferView), **changed})

    def backups(self) -> list[v.BackupView]:
        if not self.oversees or self.op.state != OperationState.ACTIVE:
            return []
        snapshot = build_snapshot(self.s, self.op, self.policy, self.now)
        return [self._backup(b) for b in backup.find_all(snapshot, asks.so_far(self.s, self.op.id).answered)]

    def _backup(self, found: backup.Backup) -> v.BackupView:
        offer, edge = self.latest[uuid.UUID(found.lot_id)], found.edge
        if edge is None:
            return v.BackupView(
                offer_id=offer.id, failure=found.failure, found=False, need=None, destination=None, vehicle=None,
                pickup_start=None, landed_cost_fils=None, cost_change_fils=None, needs_review=False,
                usable_until=None, obstacle=self._obstacle(found), would_ask=self._would_ask(found),
            )  # fmt: skip
        return v.BackupView(
            offer_id=offer.id,
            failure=found.failure,
            found=True,
            need=edge.demand_code,
            destination=self.demands[uuid.UUID(edge.demand_id)].location,
            vehicle=edge.vehicle,
            pickup_start=edge.pickup_start,
            landed_cost_fils=edge.landed_fils,
            cost_change_fils=edge.landed_fils - offer.landed_cost_fils,
            needs_review=edge.needs_review,
            usable_until=found.usable_until,
            obstacle=None,
            would_ask=None,
        )

    def _would_ask(self, found: backup.Backup) -> str | None:
        if (gap := found.gap) is None:
            return None
        rows, id_ = {
            Role.SUPPLIER: (self.lots, gap.lot_id),
            Role.RECIPIENT: (self.demands, gap.demand_id),
            Role.CARRIER: (self.slots, gap.slot_id),
        }[gap.role]
        row = rows[uuid.UUID(id_)]
        change = changes.record(self.ctx, gap.field, getattr(row, gap.field), gap.value)
        return f"{self.orgs.get(uuid.UUID(gap.org_id), gap.role)}: {changes.in_words([change])}"

    def _obstacle(self, found: backup.Backup) -> str:
        near = found.nearest
        if near is None:
            return (
                "Nobody else here needs it" if found.failure == backup.Failure.BUYER else "No other vehicle can go"
            )
        why = near.findings[0].message if near.findings else "The other vehicle or the budget is already used"
        where = self.demands[uuid.UUID(near.demand_id)].location if near.demand_id else None
        return f"{where}: {why}" if where else why

    def shipment(self, shipment: m.Shipment) -> v.ShipmentView:
        offer = self.offers[shipment.offer_id]
        slot, demand = self.slots[offer.slot_id], self.demands[offer.demand_id]
        evidence = self.evidence.get(shipment.id, [])
        signed = {(e.step, e.role) for e in evidence}
        state = ShipmentState(shipment.state)
        ready, moving = state == ShipmentState.READY_FOR_PICKUP, state == ShipmentState.IN_CUSTODY
        arriving = moving or state == ShipmentState.DELIVERED_PENDING_RECEIPT
        after_pickup = offer.delivery_end - offer.pickup_end
        cutoff = self.op.clearance_deadline - timedelta(minutes=self.policy.clearance_buffer_minutes)

        step = start = None
        if ready and self.role in (Role.SUPPLIER, Role.CARRIER) and ("pickup", self.role) not in signed:
            step, start = "pickup", offer.pickup_end
        elif arriving and self.role in (Role.CARRIER, Role.RECIPIENT) and ("delivery", self.role) not in signed:
            step, start = "delivery", offer.delivery_end
        elif state == ShipmentState.RECEIPT_VERIFIED and self.role == Role.RECIPIENT and not shipment.installed_at:
            step, start = "installed", shipment.received_at

        changed = {
            "offer": offer.code,
            "lot": offer.terms["lot"],
            "item": offer.terms["item"],
            "mass_g": offer.mass_g,
            "gate": offer.terms["gate"],
            "destination": offer.terms["destination"],
            "vehicle": slot.vehicle.code,
            "pickup_end": offer.pickup_end,
            "latest_pickup": min(demand.receive_until - after_pickup, slot.block_end - after_pickup, cutoff),
            "delivery_end": offer.delivery_end,
            "procurement_reference": offer.terms["procurement_reference"]
            if self.oversees or self.role == Role.RECIPIENT
            else None,
            "evidence": [
                v.EvidenceView(by=self.name(e.actor_id) or e.role, at=e.attested_at, **self._evidence_fields(e))
                for e in evidence
            ],
            "pickup_code": handover_code(shipment.id, "pickup") if ready and self.role == Role.SUPPLIER else None,
            "delivery_code": handover_code(shipment.id, "delivery")
            if (ready or arriving) and self.role == Role.RECIPIENT
            else None,
            "next_step": step,
            "next_step_from": start,
        }
        return v.ShipmentView(**{**self.shared(shipment, v.ShipmentView), **changed})

    @staticmethod
    def _evidence_fields(e: m.Evidence) -> dict:
        names = ("step", "role", "quantity", "condition", "intended_use", "procurement_reference", "note")
        return {k: getattr(e, k) for k in names}

    def ask(self, a: m.Ask) -> v.AskView:
        lot, mine = self.lots[a.lot_id], (a.org_id, a.role) == (self.org, self.role)
        waiting = a.state == AskState.OPEN and self.now < a.expires_at
        same = (
            "id",
            "code",
            "lot_id",
            "mass_g",
            "role",
            "state",
            "changes",
            "question",
            "expires_at",
            "created_at",
        )
        return v.AskView(
            **{k: getattr(a, k) for k in same},
            lot=lot.code,
            item=lot.title,
            to=self.orgs.get(a.org_id, a.role),
            obstacle=a.obstacle if self.oversees else None,
            destination=self.demands[a.demand_id].location if self.oversees else None,
            decided_at=a.decided_at,
            can_answer=mine and waiting and self.op.state == OperationState.ACTIVE,
        )

    def cases(self) -> list[v.CaseView]:
        if not self.oversees:
            return []
        rows = self.s.scalars(
            select(m.ExceptionCase)
            .where(m.ExceptionCase.operation_id == self.op.id)
            .order_by(m.ExceptionCase.state, m.ExceptionCase.opened_at, m.ExceptionCase.id)
        )
        return [
            v.CaseView(
                **self.shared(c, v.CaseView),
                lot=self.lots[c.lot_id].code if c.lot_id else None,
                offer_id=c.entity_id if c.entity_type == "offer" else None,
                needs_disposition=c.type in NEEDS_DISPOSITION
                or (c.type == "CUSTODY_CONFLICT" and self.op.state == "CLEARANCE_CLOSED"),
            )
            for c in rows
        ]

    def messages(self) -> list[v.MessageView]:
        rows = self.s.scalars(
            select(m.Message)
            .where(m.Message.operation_id == self.op.id)
            .order_by(m.Message.created_at.desc(), m.Message.recorded_at.desc())
            .limit(200)
        )
        made = self.s.scalars(select(m.Proposal).where(m.Proposal.operation_id == self.op.id))
        proposals = {p.message_id: p for p in made}
        out = []
        for x in rows:
            sender = self.members.get(x.sender_id)
            mine = x.target_org_id == self.org or (sender is not None and sender.organization_id == self.org)
            if not (self.oversees or mine):
                continue
            offer = self.offers.get(x.offer_id)
            out.append(
                v.MessageView(
                    **{k: getattr(x, k) for k in ("id", "template", "body", "status", "classification")},
                    reply_to_id=x.reply_to_id,
                    created_at=x.created_at,
                    to=self.orgs.get(x.target_org_id),
                    sender=sender.display_name if sender else None,
                    offer=offer.code if offer else None,
                    mine=mine,
                    proposal=self.proposal(proposals[x.id]) if x.id in proposals else None,
                )
            )
        return out

    def proposal(self, p: m.Proposal) -> v.ProposalView:
        offer = self.offer(self.offers[p.offer_id])
        answers = p.kind in (ProposalKind.ACCEPT, ProposalKind.DECLINE)
        possible = offer.can_answer if answers else offer.can_cancel
        return v.ProposalView(
            **{k: getattr(p, k) for k in ("id", "kind", "state", "changes", "works", "reader")},
            can_confirm=p.state == ProposalState.OPEN and (p.org_id, p.role) == (self.org, self.role) and possible,
        )

    def operation(self) -> v.OperationView:
        due = schedule.next_due(self.s, self.op, self.now)
        cutoff = self.op.clearance_deadline - timedelta(minutes=self.policy.clearance_buffer_minutes)
        return v.OperationView(
            **self.shared(self.op, v.OperationView),
            now=self.now,
            latest_egress=cutoff,
            next_due=v.DueView(at=due.at, label=due.label) if due else None,
        )

    def build(self, system: v.SystemView | None = None) -> v.Snapshot:
        system = system or system_view(self.s, self.op.id)
        user = self.members[self.actor.user_id]
        return v.Snapshot(
            tag=tag_of(self.op, system),
            viewer=v.ViewerView(
                name=user.display_name, handle=user.handle, role=self.role, organization=user.organization.name
            ),
            operation=self.operation(),
            system=system,
            policy=v.PolicyView(**self.shared(self.policy, v.PolicyView)) if self.oversees else None,
            lots=[self.lot(x) for x in self.lots.values() if self.mine_lot(x)],
            demands=[self.demand(x) for x in self.demands.values() if self.mine_demand(x)],
            slots=[self.slot(x) for x in self.slots.values() if self.mine_slot(x)],
            offers=[self.offer(x) for x in self.offers.values() if self.mine_offer(x)],
            backups=self.backups(),
            shipments=[
                self.shipment(x) for x in self.shipments.values() if self.mine_offer(self.offers[x.offer_id])
            ],
            asks=[self.ask(a) for a in self.asks if self.oversees or (a.org_id, a.role) == (self.org, self.role)],
            cases=self.cases(),
            messages=self.messages(),
            metrics=metrics.compute(self.s, self.op, self.now) if self.oversees else None,
        )


def submission_view(row: m.RawSubmission) -> v.SubmissionView:
    return v.SubmissionView(**{k: getattr(row, k) for k in v.SubmissionView.model_fields})
