"""Integration tests run on a real PostgreSQL. Each test worker keeps its own database."""

import os
import uuid

import psycopg
import pytest
from sqlalchemy.engine import make_url

BASE = make_url(
    os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://aftershow:aftershow@127.0.0.1:5433/aftershow_test")
)
NAME = f"{BASE.database}_{os.environ.get('PYTEST_XDIST_WORKER', 'main')}"
os.environ["DATABASE_URL"] = BASE.set(database=NAME).render_as_string(hide_password=False)
os.environ["LLM_MODE"] = "fixture"
os.environ["APP_MODE"] = "demo"


@pytest.fixture(scope="session")
def database():
    """A freshly migrated database, so the tests also prove the migrations."""
    from alembic import command
    from alembic.config import Config

    from app.persistence.db import get_engine

    admin = BASE.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(admin, autocommit=True) as conn:
        if not conn.execute("select 1 from pg_database where datname = %s", [NAME]).fetchone():
            conn.execute(f'create database "{NAME}"')
            # Skips waiting for the disk on commit. Locking and isolation are unchanged.
            conn.execute(f'alter database "{NAME}" set synchronous_commit = off')
    # Emptying the schema is much faster than dropping the database, which forces a checkpoint.
    ours = BASE.set(drivername="postgresql", database=NAME).render_as_string(hide_password=False)
    with psycopg.connect(ours, autocommit=True) as conn:
        conn.execute("drop schema public cascade")
        conn.execute("create schema public")
    command.upgrade(Config("alembic.ini"), "head")
    yield
    get_engine().dispose()


@pytest.fixture
def op_id(database) -> uuid.UUID:
    from app.fixtures.seed import seed_scenario
    from app.persistence.db import unit_of_work

    with unit_of_work() as session:
        return seed_scenario(session)


@pytest.fixture
def demo(op_id):
    from tests.driver import Driver

    return Driver(op_id)


@pytest.fixture
def with_worker(monkeypatch):
    """For tests about the worker itself. The others also pass with AGENT_RUNS=requests."""
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "agent_runs", "worker")
