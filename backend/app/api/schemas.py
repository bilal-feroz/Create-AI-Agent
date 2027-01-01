"""What each role is shown. A field that is null was left out on purpose."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.domain.metrics import Metrics


class ViewerView(BaseModel):
    name: str
    handle: str
    role: str
    organization: str


class DueView(BaseModel):
    at: datetime
    label: str


class OperationView(BaseModel):
    id: uuid.UUID
    label: str
    scenario: str | None
    synthetic: bool
    timezone: str
    state: str
    starts_at: datetime
    clearance_deadline: datetime
    latest_egress: datetime
    clock_mode: str
    now: datetime
    escalation_contact: str
    snapshot_version: int
    event_seq: int
    next_due: DueView | None


class SystemView(BaseModel):
    """Real health of the agent, not of the scenario."""

    app_mode: str
    agent_runs: str
    llm_mode: str
    llm_model: str | None
    worker_alive: bool
    worker_seen_seconds_ago: float | None
    tasks_waiting: int
    tasks_failed: int


class PolicyView(BaseModel):
    version: int
    clearance_buffer_minutes: int
    offer_ttl_minutes: int
    min_notice_minutes: int
    min_decision_minutes: int
    max_offer_attempts: int
    operation_budget_fils: int
    auto_authority_fils: int
    transaction_cap_fils: int
    cancellation_fee_fils: int
    allowed_categories: list[str]


class FindingView(BaseModel):
    code: str
    message: str
    measured: Any = None
    limit: Any = None


class FieldReading(BaseModel):
    value: Any
    span: str | None
    start: int | None
    end: int | None
    # read from the text, seen in the photo, conflict or missing
    status: str


class SubmissionView(BaseModel):
    id: uuid.UUID
    kind: str
    language: str
    text: str
    parser: str
    parse_status: str
    # The photo itself is not kept, only the fact that there was one.
    from_photo: bool
    fields: dict[str, FieldReading]
    questions: list[str]
    created_at: datetime


class LotView(BaseModel):
    id: uuid.UUID
    code: str
    title: str
    supplier: str
    state: str
    version: int
    category: str | None
    material: str | None
    quantity: int | None
    unit_mass_g: int | None
    mass_g: int | None
    length_mm: int | None
    width_mm: int | None
    height_mm: int | None
    packed_volume_l: int | None
    max_packed_length_mm: int | None
    condition: str | None
    gate_code: str
    ready_from: datetime | None
    available_until: datetime | None
    asking_price_fils: int | None
    branding: str | None
    powered: bool
    release_confirmed: bool
    nonstructural_attested: bool
    nonhazardous_attested: bool
    brand_release_confirmed: bool
    confirmed_by: str | None
    confirmed_at: datetime | None
    offer_attempts: int
    blocked_by: list[FindingView]
    disposition: str | None
    offer_id: uuid.UUID | None
    next_step: str
    submission: SubmissionView | None


class DemandView(BaseModel):
    id: uuid.UUID
    code: str
    title: str
    recipient: str
    status: str
    version: int
    category: str | None
    materials: list[str]
    quantity: int | None
    reserved_quantity: int
    fulfilled_quantity: int
    length_mm: int | None
    width_mm: int | None
    height_mm: int | None
    tol_length_mm: int | None
    tol_width_mm: int | None
    tol_height_mm: int | None
    conditions: list[str]
    location: str | None
    receive_from: datetime | None
    receive_until: datetime | None
    max_landed_cost_fils: int | None
    procurement_reference: str | None
    confirmed_at: datetime | None
    cancel_reason: str | None
    submission: SubmissionView | None


class SlotView(BaseModel):
    id: uuid.UUID
    code: str
    vehicle: str
    carrier: str
    state: str
    version: int
    block_start: datetime
    block_end: datetime
    gate_code: str
    destinations: list[str]
    loading_start: datetime
    loading_minutes: int
    unloading_minutes: int
    max_weight_g: int
    max_volume_l: int
    max_length_mm: int
    quote_fils: int
    quote_expires_at: datetime
    held_by: str | None


class ApprovalView(BaseModel):
    role: str
    decision: str | None
    by: str | None
    at: datetime | None
    reason: str | None


class OfferView(BaseModel):
    id: uuid.UUID
    code: str
    state: str
    attempt: int
    lot_id: uuid.UUID
    lot: str
    item: str
    need: str
    destination: str
    slot: str
    vehicle: str
    gate: str
    quantity: int
    mass_g: int
    pickup_start: datetime
    pickup_end: datetime
    delivery_start: datetime
    delivery_end: datetime
    expires_at: datetime
    slack_minutes: int
    created_at: datetime
    committed_at: datetime | None
    closed_at: datetime | None
    close_reason: str | None
    supersedes: str | None
    policy_version: int
    terms_hash: str
    needs_review: bool
    procurement_reference: str | None
    lot_price_fils: int | None
    carrier_quote_fils: int | None
    landed_cost_fils: int | None
    approvals: list[ApprovalView]
    can_answer: bool
    can_cancel: bool


class BackupView(BaseModel):
    """What the agent would do if the buyer or the vehicle of a trip dropped out now."""

    offer_id: uuid.UUID
    # buyer or vehicle
    failure: str
    # False means that the lot would be stranded. Then only `obstacle` says more.
    found: bool
    need: str | None
    destination: str | None
    vehicle: str | None
    pickup_start: datetime | None
    landed_cost_fils: int | None
    cost_change_fils: int | None
    needs_review: bool
    usable_until: datetime | None
    obstacle: str | None
    # What the agent would ask someone for first, if that would save the trip.
    would_ask: str | None


class DeadlineTrip(BaseModel):
    """What another closing time would do to one booked trip."""

    lot: str
    destination: str
    pickup_end: datetime
    fits: bool
    # Only when it does not fit: the trip the agent would offer instead, if there is one.
    instead: str | None


class EvidenceView(BaseModel):
    step: str
    role: str
    by: str
    at: datetime
    quantity: int
    condition: str | None
    intended_use: str | None
    procurement_reference: str | None
    note: str | None


class ShipmentView(BaseModel):
    id: uuid.UUID
    offer_id: uuid.UUID
    offer: str
    lot_id: uuid.UUID
    lot: str
    item: str
    quantity: int
    mass_g: int
    state: str
    gate: str
    destination: str
    vehicle: str
    pickup_end: datetime
    latest_pickup: datetime
    delivery_end: datetime
    picked_up_at: datetime | None
    delivered_at: datetime | None
    received_at: datetime | None
    installed_at: datetime | None
    procurement_reference: str | None
    evidence: list[EvidenceView]
    # Shown only to the person who hands the code over.
    pickup_code: str | None
    delivery_code: str | None
    # What the viewer can confirm next, and the earliest time it is accepted.
    next_step: str | None
    next_step_from: datetime | None


class ChangeView(BaseModel):
    label: str
    before: str
    after: str


class AskView(BaseModel):
    """One small change the agent asks one person for, because without it a lot has nowhere to go."""

    id: uuid.UUID
    code: str
    lot_id: uuid.UUID
    lot: str
    item: str
    mass_g: int
    role: str
    # The organisation that is asked.
    to: str
    state: str
    changes: list[ChangeView]
    question: str
    # Only for the people who run the evening: what is in the way, and where the lot would go.
    obstacle: str | None
    destination: str | None
    expires_at: datetime
    created_at: datetime
    decided_at: datetime | None
    can_answer: bool


class CaseView(BaseModel):
    id: uuid.UUID
    type: str
    urgency: str
    lot: str | None
    offer_id: uuid.UUID | None
    summary: str
    suggestion: str
    reasons: list[str]
    assigned_role: str
    due_at: datetime | None
    state: str
    opened_at: datetime
    resolved_at: datetime | None
    resolution: str | None
    needs_disposition: bool


class ProposalView(BaseModel):
    """What the agent understood from someone's own words, until they confirm it."""

    id: uuid.UUID
    kind: str
    state: str
    changes: list[ChangeView]
    # Whether a trip was found when the change was tried out. Null when nothing was tried.
    works: bool | None
    reader: str
    can_confirm: bool


class MessageView(BaseModel):
    id: uuid.UUID
    template: str
    body: str
    to: str | None
    sender: str | None
    offer: str | None
    status: str
    classification: str | None
    reply_to_id: uuid.UUID | None
    created_at: datetime
    mine: bool
    proposal: ProposalView | None


class Snapshot(BaseModel):
    tag: str | None
    viewer: ViewerView
    operation: OperationView
    system: SystemView
    policy: PolicyView | None
    lots: list[LotView]
    demands: list[DemandView]
    slots: list[SlotView]
    offers: list[OfferView]
    backups: list[BackupView]
    shipments: list[ShipmentView]
    asks: list[AskView]
    cases: list[CaseView]
    messages: list[MessageView]
    metrics: Metrics | None


class EventView(BaseModel):
    seq: int
    id: uuid.UUID
    type: str
    actor_kind: str
    actor: str | None
    entity_type: str
    entity_id: uuid.UUID
    lot_id: uuid.UUID | None
    reason: str | None
    summary: str
    data: dict[str, Any]
    correlation_id: uuid.UUID
    causation_id: uuid.UUID | None
    occurred_at: datetime
    recorded_at: datetime


class PlanView(BaseModel):
    id: uuid.UUID
    number: int
    trigger: str
    snapshot_version: int
    snapshot_sha256: str
    solver: str
    status: str
    objective: dict[str, int | None]
    reject_counts: dict[str, int]
    warnings: list[str]
    runtime_ms: float
    planned_at: datetime


class CandidateView(BaseModel):
    lot: str
    lot_id: uuid.UUID
    need: str | None
    slot: str | None
    feasible: bool
    selected: bool
    findings: list[FindingView]
    note: str | None
    landed_fils: int | None
    mass_g: int | None
    slack_minutes: int | None


class OperationSummary(BaseModel):
    id: uuid.UUID
    label: str
    state: str
    synthetic: bool
    clearance_deadline: datetime
    role: str
