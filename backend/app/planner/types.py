"""Immutable planner inputs and outputs. The planner never touches the database."""

import hashlib
import json
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from typing import Any

from app.domain.reasons import Reason


@dataclass(frozen=True, slots=True)
class Dims:
    length: int
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class LotSnap:
    id: str
    code: str
    supplier_org_id: str
    category: str | None
    material: str | None
    quantity: int | None
    unit_mass_g: int | None
    dims: Dims | None
    packed_volume_l: int | None
    max_packed_length_mm: int | None
    condition: str | None
    gate: str
    ready_from: datetime | None
    available_until: datetime | None
    price_fils: int | None
    release_confirmed: bool
    nonstructural: bool
    nonhazardous: bool
    powered: bool
    branding: str | None
    brand_release: bool
    confirmed: bool
    attempts: int = 0

    @property
    def mass_g(self) -> int:
        return (self.quantity or 0) * (self.unit_mass_g or 0)


@dataclass(frozen=True, slots=True)
class DemandSnap:
    id: str
    code: str
    recipient_org_id: str
    category: str
    materials: tuple[str, ...]
    requested: int
    remaining: int
    dims: Dims
    tolerance: Dims
    conditions: tuple[str, ...]
    location: str
    receive_from: datetime
    receive_until: datetime
    max_landed_fils: int
    handling_confirmed: bool
    verified: bool


@dataclass(frozen=True, slots=True)
class SlotSnap:
    id: str
    code: str
    carrier_org_id: str
    vehicle: str
    block_start: datetime
    block_end: datetime
    gate: str
    destinations: tuple[str, ...]
    loading_start: datetime
    loading_minutes: int
    unloading_minutes: int
    max_weight_g: int
    max_volume_l: int
    max_length_mm: int
    quote_fils: int
    quote_expires_at: datetime
    confirmed: bool


@dataclass(frozen=True, slots=True)
class GateSnap:
    code: str
    opens_at: datetime
    closes_at: datetime
    capacity: int


@dataclass(frozen=True, slots=True)
class RouteSnap:
    gate: str
    destination: str
    minutes: int


@dataclass(frozen=True, slots=True)
class PolicySnap:
    version: int
    allowed_categories: tuple[str, ...]
    clearance_buffer_minutes: int
    offer_ttl_minutes: int
    min_notice_minutes: int
    min_decision_minutes: int
    max_offer_attempts: int
    operation_budget_fils: int
    auto_authority_fils: int
    transaction_cap_fils: int


@dataclass(frozen=True, slots=True)
class LockedUse:
    """Resources already consumed by an active hold, reservation or shipment."""

    lot_id: str
    demand_id: str
    slot_id: str
    quantity: int
    vehicle: str
    block_start: datetime
    block_end: datetime
    gate: str
    pickup_start: datetime
    pickup_end: datetime
    cost_fils: int


@dataclass(frozen=True, slots=True)
class Snapshot:
    operation_id: str
    version: int
    now: datetime
    deadline: datetime
    policy: PolicySnap
    gates: tuple[GateSnap, ...]
    routes: tuple[RouteSnap, ...]
    lots: tuple[LotSnap, ...]
    demands: tuple[DemandSnap, ...]
    slots: tuple[SlotSnap, ...]
    locked: tuple[LockedUse, ...] = ()
    # Pairs the recipient already turned down. They are not offered again automatically.
    blocked_pairs: frozenset[tuple[str, str]] = frozenset()
    # Exposure from finished reservations, which hold no vehicle but still count against budget.
    settled_fils: int = 0

    @property
    def exposure_fils(self) -> int:
        return self.settled_fils + sum(u.cost_fils for u in self.locked)

    def digest(self) -> str:
        data = asdict(self)
        data["blocked_pairs"] = sorted(self.blocked_pairs)
        return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Finding:
    """One failed check, with the numbers that made it fail."""

    code: Reason
    message: str
    measured: Any = None
    limit: Any = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": str(self.code),
            "message": self.message,
            "measured": _plain(self.measured),
            "limit": _plain(self.limit),
        }


def _plain(value: Any) -> Any:
    return value.isoformat() if isinstance(value, datetime) else value


@dataclass(frozen=True, slots=True)
class Edge:
    """A feasible trip: one whole lot, to one demand, in one vehicle slot."""

    lot_id: str
    lot_code: str
    demand_id: str
    demand_code: str
    slot_id: str
    slot_code: str
    vehicle: str
    block_start: datetime
    block_end: datetime
    gate: str
    quantity: int
    mass_g: int
    pickup_start: datetime
    pickup_end: datetime
    delivery_start: datetime
    delivery_end: datetime
    expires_at: datetime
    lot_price_fils: int
    carrier_quote_fils: int
    slack_minutes: int
    needs_review: bool

    @property
    def landed_fils(self) -> int:
        return self.lot_price_fils + self.carrier_quote_fils

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.lot_code, self.demand_code, self.slot_code)

    def locked(self) -> LockedUse:
        """The same trip once it is booked."""
        names = (f.name for f in fields(LockedUse) if f.name != "cost_fils")
        return LockedUse(cost_fils=self.landed_fils, **{name: getattr(self, name) for name in names})


@dataclass(frozen=True, slots=True)
class Candidate:
    lot_id: str
    lot_code: str
    demand_id: str | None
    demand_code: str | None
    slot_id: str | None
    slot_code: str | None
    findings: tuple[Finding, ...]
    edge: Edge | None = None

    @property
    def feasible(self) -> bool:
        return self.edge is not None


@dataclass(frozen=True, slots=True)
class Objective:
    mass_g: int = 0
    demands_filled: int = 0
    cost_fils: int = 0
    min_slack_minutes: int | None = None

    def as_dict(self) -> dict[str, int | None]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class PlanResult:
    solver: str
    status: str
    edges: tuple[Edge, ...]
    objective: Objective
    runtime_ms: float
    explored: int = 0
    warnings: tuple[str, ...] = field(default=())
