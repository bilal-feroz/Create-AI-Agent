"""The same evening many times over, with buyers and vehicles that drop out at random.

Nothing is stored and no model is asked. The same question always has the same answer, so it is worked out once.
"""

import time
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel

from app.api.access import demo_only
from app.api.limits import once_more
from app.fixtures.snapshots import full_hall
from app.planner.evenings import Evening, many

router = APIRouter(tags=["demo"], dependencies=[Depends(demo_only)])

# So few that one answer takes about a second, and the page can fill up while the next ones are worked out.
AT_ONCE = 10
PARTS = 6


class EveningView(BaseModel):
    """Grams that left in time, for the same evening and the same trouble. See planner/evenings.py."""

    planned_g: int
    dropped_out: int
    trips_broken: int
    plan_once_g: int
    simple_g: int
    agent_g: int
    foresight_g: int
    plans: int
    broken_rules: int


class EveningsView(BaseModel):
    lots: int
    buyers: int
    vehicles: int
    # How many parts there are in total.
    parts: int
    evenings: list[EveningView]
    runtime_ms: int


@lru_cache(maxsize=1000)
def _run(chance: int, seed: int, part: int) -> EveningsView:
    started = time.perf_counter()
    numbers = range(part * AT_ONCE, (part + 1) * AT_ONCE)
    start = full_hall(numbers[0])
    evenings = many(full_hall, numbers, seed=seed, chance=chance / 100)
    return EveningsView(
        lots=len(start.lots),
        buyers=len(start.demands),
        vehicles=len({s.vehicle for s in start.slots}),
        parts=PARTS,
        evenings=[EveningView(**{f: getattr(x, f) for f in Evening.__slots__}) for x in evenings],
        runtime_ms=round((time.perf_counter() - started) * 1000),
    )


@router.get("/demo/evenings")
def evenings(
    request: Request,
    response: Response,
    chance: Annotated[int, Query(description="Percent", ge=0, le=50, multiple_of=10)] = 20,
    seed: Annotated[int, Query(ge=1, le=9)] = 1,
    part: Annotated[int, Query(ge=0, lt=PARTS)] = 0,
) -> EveningsView:
    """A busy hall, ten made-up evenings at a time. How often people drop out is assumed, not measured."""
    once_more(request, "evenings", 400, "Many evenings were run from your network. Please try again later.")
    response.headers["cache-control"] = "public, max-age=3600"
    return _run(chance, seed, part)
