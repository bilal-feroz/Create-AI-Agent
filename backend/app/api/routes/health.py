from fastapi import APIRouter, Response
from pydantic import BaseModel
from sqlalchemy import text

from app.api.schemas import SystemView
from app.api.views import system_view
from app.persistence.db import unit_of_work

router = APIRouter(tags=["health"])


class Alive(BaseModel):
    status: str


class Ready(BaseModel):
    status: str
    migration: str
    system: SystemView


@router.get("/healthz")
def healthz() -> Alive:
    return Alive(status="ok")


@router.get("/readyz")
def readyz(response: Response) -> Ready:
    """Database reachable and migrated, and the worker alive. Without a worker this answers 503."""
    with unit_of_work() as s:
        migration = s.scalar(text("select version_num from alembic_version"))
        system = system_view(s)
    if not system.worker_alive:
        response.status_code = 503
    return Ready(status="ok" if system.worker_alive else "worker_down", migration=migration, system=system)
