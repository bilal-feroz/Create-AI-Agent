"""Settings have to work on a host that words them differently, and refuse the unsafe ones."""

import os
import subprocess
import sys

import pytest
from pydantic import ValidationError

from app.config import DEV_SECRET, Settings


def settings(**values) -> Settings:
    return Settings(_env_file=None, **values)


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_every_common_database_address_works(scheme):
    given = f"{scheme}://user:pass@db.internal:5432/aftershow"
    assert settings(database_url=given).database_url == "postgresql+psycopg://user:pass@db.internal:5432/aftershow"


def test_a_key_switches_the_model_on_in_auto_mode():
    assert settings(llm_mode="auto", llm_api_key="key").llm_mode == "live"
    assert settings(llm_mode="auto", llm_api_key="").llm_mode == "fixture"


def test_the_example_secret_only_works_on_this_machine():
    assert settings(allowed_origins="http://localhost:3000,http://127.0.0.1:3000", session_secret=DEV_SECRET)
    with pytest.raises(ValidationError, match="SESSION_SECRET"):
        settings(allowed_origins="https://demo.example.com", session_secret=DEV_SECRET)
    assert settings(allowed_origins="https://demo.example.com", session_secret="x" * 40)


def test_real_deadlines_need_the_worker():
    assert settings(agent_runs="requests", clock_mode="simulated")
    with pytest.raises(ValidationError, match="AGENT_RUNS"):
        settings(agent_runs="requests", clock_mode="real")


def test_on_vercel_the_api_sits_under_api_and_works_without_a_worker():
    """In processes of their own, because the entry file sets the environment before anything else is read."""
    code = """
from fastapi.testclient import TestClient
from app.config import get_settings
from app.vercel import app
print(get_settings().agent_runs, get_settings().origins, TestClient(app).get("/api/healthz").json())
"""

    def start(secret: str) -> subprocess.Popen:
        env = {**os.environ, "VERCEL_PROJECT_PRODUCTION_URL": "demo.vercel.app", "SESSION_SECRET": secret}
        pipe = subprocess.PIPE
        return subprocess.Popen([sys.executable, "-c", code], env=env, stdout=pipe, stderr=pipe, text=True)

    safe, unsafe = start("x" * 40), start(DEV_SECRET)
    assert safe.communicate()[0].strip() == "requests ['https://demo.vercel.app'] {'status': 'ok'}"
    assert "SESSION_SECRET must be set" in unsafe.communicate()[1]
