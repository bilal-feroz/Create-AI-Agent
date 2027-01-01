"""Controlled vocabularies. Every stored status and reason comes from here."""

from enum import StrEnum


class Role(StrEnum):
    COORDINATOR = "coordinator"
    REVIEWER = "reviewer"
    SUPPLIER = "supplier"
    RECIPIENT = "recipient"
    CARRIER = "carrier"


class ActorKind(StrEnum):
    AGENT = "agent"
    TIMER = "system_timer"
    PARTICIPANT = "participant"
    REVIEW = "human_review"


class Category(StrEnum):
    DISPLAY_PANEL_NONSTRUCTURAL = "DISPLAY_PANEL_NONSTRUCTURAL"
    FREESTANDING_FURNITURE = "FREESTANDING_FURNITURE"
    CARPET_TILE = "CARPET_TILE"
    DISPLAY_COUNTER = "DISPLAY_COUNTER"
    # Recognised so they can be named and refused, never planned.
    POWERED_SIGN = "POWERED_SIGN"
    STRUCTURAL_COMPONENT = "STRUCTURAL_COMPONENT"


SAFE_CATEGORIES = frozenset(
    {
        Category.DISPLAY_PANEL_NONSTRUCTURAL,
        Category.FREESTANDING_FURNITURE,
        Category.CARPET_TILE,
        Category.DISPLAY_COUNTER,
    }
)


class Material(StrEnum):
    PLYWOOD = "PLYWOOD"
    MDF = "MDF"
    WOOD = "WOOD"
    METAL = "METAL"
    PLASTIC = "PLASTIC"
    TEXTILE = "TEXTILE"
    MIXED = "MIXED"


class Condition(StrEnum):
    GOOD = "GOOD"
    FAIR = "FAIR"
    DAMAGED = "DAMAGED"


class Branding(StrEnum):
    UNBRANDED = "UNBRANDED"
    BRANDED = "BRANDED"


class OperationState(StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    CLEARANCE_CLOSED = "CLEARANCE_CLOSED"
    RECONCILED = "RECONCILED"


class LotState(StrEnum):
    DRAFT = "DRAFT"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    ELIGIBLE_AVAILABLE = "ELIGIBLE_AVAILABLE"
    HELD = "HELD"
    RESERVED = "RESERVED"
    PICKED_UP = "PICKED_UP"
    DELIVERED_RECEIPT_PENDING = "DELIVERED_RECEIPT_PENDING"
    REUSE_INTENT_VERIFIED = "REUSE_INTENT_VERIFIED"
    REUSE_INSTALLED_VERIFIED = "REUSE_INSTALLED_VERIFIED"
    EXCEPTION = "EXCEPTION"
    EXCLUDED = "EXCLUDED"
    WITHDRAWN = "WITHDRAWN"
    UNPLACED_AT_CLOSE = "UNPLACED_AT_CLOSE"


class DemandState(StrEnum):
    """Stored states only. Reserved and fulfilled are derived from the counters."""

    DRAFT = "DRAFT"
    VERIFIED_OPEN = "VERIFIED_OPEN"
    CANCELLED = "CANCELLED"


class SlotState(StrEnum):
    DRAFT = "DRAFT"
    CONFIRMED = "CONFIRMED"
    WITHDRAWN = "WITHDRAWN"


class OfferState(StrEnum):
    PENDING_ACCEPTANCES = "PENDING_ACCEPTANCES"
    ACCEPTED_ALL = "ACCEPTED_ALL"
    COMMITTED = "COMMITTED"
    COMPLETED = "COMPLETED"
    EXPIRED = "EXPIRED"
    DECLINED = "DECLINED"
    SUPERSEDED = "SUPERSEDED"
    CANCELLED_PRE_PICKUP = "CANCELLED_PRE_PICKUP"
    EXCEPTION = "EXCEPTION"


class HoldState(StrEnum):
    SOFT_ACTIVE = "SOFT_ACTIVE"
    COMMITTED_ACTIVE = "COMMITTED_ACTIVE"
    RELEASED_PRE_PICKUP = "RELEASED_PRE_PICKUP"
    EXPIRED = "EXPIRED"
    RELEASED_ON_COMPLETION = "RELEASED_ON_COMPLETION"


ACTIVE_HOLDS = (HoldState.SOFT_ACTIVE, HoldState.COMMITTED_ACTIVE)


class ShipmentState(StrEnum):
    READY_FOR_PICKUP = "READY_FOR_PICKUP"
    IN_CUSTODY = "IN_CUSTODY"
    DELIVERED_PENDING_RECEIPT = "DELIVERED_PENDING_RECEIPT"
    RECEIPT_VERIFIED = "RECEIPT_VERIFIED"
    CANCELLED_PRE_PICKUP = "CANCELLED_PRE_PICKUP"
    EXCEPTION = "EXCEPTION"


class Decision(StrEnum):
    ACCEPT = "accept"
    DECLINE = "decline"


class EvidenceStep(StrEnum):
    PICKUP = "pickup"
    DELIVERY = "delivery"
    INSTALLED = "installed"


class ProposalKind(StrEnum):
    """What the agent understood from someone's own words."""

    ACCEPT = "ACCEPT"
    DECLINE = "DECLINE"
    CANCEL = "CANCEL"
    CHANGE = "CHANGE"


class ProposalState(StrEnum):
    OPEN = "OPEN"
    CONFIRMED = "CONFIRMED"
    DISMISSED = "DISMISSED"


class AskState(StrEnum):
    """A question from the agent to one person."""

    OPEN = "OPEN"
    AGREED = "AGREED"
    REFUSED = "REFUSED"
    # Nobody answered in time.
    LAPSED = "LAPSED"
    # The agent took it back, because the situation changed.
    WITHDRAWN = "WITHDRAWN"


class TaskType(StrEnum):
    REPLAN = "REPLAN"
    COMMIT_OFFER = "COMMIT_OFFER"
    EXPIRE_OFFER = "EXPIRE_OFFER"
    REMIND_ACCEPTANCES = "REMIND_ACCEPTANCES"
    EXPIRE_ASK = "EXPIRE_ASK"
    PREPARE_PICKUP = "PREPARE_PICKUP"
    CHECK_PICKUP = "CHECK_PICKUP"
    CHECK_RECEIPT = "CHECK_RECEIPT"
    CLOSE_CLEARANCE = "CLOSE_CLEARANCE"


class TaskState(StrEnum):
    PENDING = "PENDING"
    LEASED = "LEASED"
    DONE = "DONE"
    FAILED = "FAILED"


class CaseType(StrEnum):
    NO_FEASIBLE_ALTERNATIVE = "NO_FEASIBLE_ALTERNATIVE"
    COST_REVIEW = "COST_REVIEW"
    COMMIT_BLOCKED = "COMMIT_BLOCKED"
    CUSTODY_CONFLICT = "CUSTODY_CONFLICT"
    PICKUP_MISSED = "PICKUP_MISSED"
    RECEIPT_OVERDUE = "RECEIPT_OVERDUE"
    RECEIPT_DISPUTE = "RECEIPT_DISPUTE"
    MESSAGE_NEEDS_ACTION = "MESSAGE_NEEDS_ACTION"
    TASK_FAILED = "TASK_FAILED"


class CaseState(StrEnum):
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"
