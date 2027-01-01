"""Settings have to work on a host that words them differently, and refuse the unsafe ones."""

import pytest
from pydantic import ValidationError

from app.config import Settings


def settings(**values) -> Settings:
    return Settings(_env_file=None, **values)


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_every_common_database_address_works(scheme):
    given = f"{scheme}://user:pass@db.internal:5432/aftershow"
    assert settings(database_url=given).database_url == "postgresql+psycopg://user:pass@db.internal:5432/aftershow"


def test_a_key_switches_the_model_on_in_auto_mode():
    assert settings(llm_mode="auto", llm_api_key="key").llm_mode == "live"
    assert settings(llm_mode="auto", llm_api_key="").llm_mode == "fixture"


def test_the_model_cannot_be_on_without_a_key():
    with pytest.raises(ValidationError, match="LLM_API_KEY"):
        settings(llm_mode="live", llm_api_key="")


def test_the_example_secret_only_works_on_this_machine():
    assert settings(allowed_origins="http://localhost:3000,http://127.0.0.1:3000")
    with pytest.raises(ValidationError, match="SESSION_SECRET"):
        settings(allowed_origins="https://demo.example.com")
    assert settings(allowed_origins="https://demo.example.com", session_secret="x" * 40)
