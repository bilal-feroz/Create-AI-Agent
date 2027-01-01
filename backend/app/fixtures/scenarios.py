"""The evenings a visitor can choose from. Each one brings a different kind of trouble to the same agent."""

from datetime import datetime
from types import ModuleType

from pydantic import BaseModel

from app.domain.enums import ProposalKind
from app.fixtures import ballroom, canonical, majlis, stage


class Trouble(BaseModel):
    """What one person writes after everything is booked. The agent reads it like any other message."""

    handle: str
    lot: str
    kind: ProposalKind = ProposalKind.CANCEL
    message: str
    summary: str


class Scenario(BaseModel):
    key: str
    title: str
    place: str
    story: str
    starts_at: datetime
    clearance_deadline: datetime
    trouble: Trouble


def _scenario(key: str, data: ModuleType, title: str, place: str, story: str, trouble: Trouble) -> Scenario:
    return Scenario(
        key=key, title=title, place=place, story=story, trouble=trouble,
        starts_at=data.START, clearance_deadline=data.DEADLINE,
    )  # fmt: skip


DEFAULT = "hall"
DATA: dict[str, ModuleType] = {"hall": canonical, "stage": stage, "ballroom": ballroom, "majlis": majlis}
SCENARIOS = [
    _scenario(
        "hall", canonical, "Exhibition hall", "Hall 01",
        "A trade show has closed and the stands come down",
        Trouble(
            handle="recipient-a", lot="P", summary="The buyer of the plywood cancels",
            message="Our event was postponed. Please cancel the delivery, we don't need it any more.",
        ),
    ),
    _scenario(
        "stage", stage, "Waterfront stage", "Pier stage",
        "The concert is over and the promenade opens again at midnight",
        Trouble(
            handle="driver", lot="B", summary="The truck for the bar counters breaks down",
            message="Our truck has engine trouble and cannot make this trip. We have to cancel it, sorry.",
        ),
    ),
    _scenario(
        "ballroom", ballroom, "Hotel ballroom", "Grand ballroom",
        "Lunch is over and a wedding needs the room tonight",
        Trouble(
            handle="community-hall", lot="R", kind=ProposalKind.CHANGE,
            summary="The buyer of the tables can only receive later",
            message="We can only receive the tables after 18:00, our crew is still building the stage.",
        ),
    ),
    _scenario(
        "majlis", majlis, "Desert majlis", "Dune camp",
        "The camp has to be off the sand before the heat",
        Trouble(
            handle="desert-lodge", lot="W", summary="The buyer of the screens cancels, the next one is far away",
            message="The lodge has no room for the screens any more. Please cancel the delivery.",
        ),
    ),
]  # fmt: skip
