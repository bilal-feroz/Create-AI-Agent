"""Settings read from the environment. Nothing here has a production default secret."""

from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-secret-change-me"
LOCAL = ("localhost", "127.0.0.1", "::1")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://aftershow:aftershow@127.0.0.1:5433/aftershow"
    app_mode: Literal["demo", "pilot"] = "demo"
    clock_mode: Literal["simulated", "real"] = "simulated"

    # auto means live when there is a key and fixture when there is none.
    llm_mode: Literal["auto", "fixture", "live"] = "fixture"
    llm_provider: Literal["anthropic"] = "anthropic"
    llm_model: str = "claude-sonnet-5-6"
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    llm_api_key: str = ""
    # The web app gives up after 60 seconds, and one failed call is tried twice.
    llm_timeout_seconds: float = 25.0
    # What the model may cost: everyone together in 24 hours, and one visitor in an hour.
    llm_readings_per_day: int = 200
    llm_readings_per_visitor: int = 20

    demos_per_visitor: int = 60

    session_secret: str = DEV_SECRET
    session_ttl_minutes: int = 720
    allowed_origins: str = "http://localhost:3000"
    log_level: str = "INFO"

    # worker: a process of its own. requests: inside the requests, for hosts without such a process.
    agent_runs: Literal["worker", "requests"] = "worker"
    worker_poll_seconds: float = 0.5
    worker_lease_seconds: int = 30

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @field_validator("database_url")
    @classmethod
    def name_our_driver(cls, url: str) -> str:
        """Hosts hand out postgres:// or postgresql:// addresses. We always connect with psycopg."""
        scheme, _, rest = url.partition("://")
        return f"postgresql+psycopg://{rest}" if scheme in ("postgres", "postgresql") else url

    @model_validator(mode="after")
    def settle_llm_mode(self) -> "Settings":
        if self.llm_mode == "auto":
            self.llm_mode = "live" if self.llm_api_key else "fixture"
        return self

    @model_validator(mode="after")
    def refuse_unsafe_settings(self) -> "Settings":
        if self.app_mode == "pilot":
            if self.session_secret == DEV_SECRET:
                raise ValueError("SESSION_SECRET must be set when APP_MODE=pilot")
            if self.clock_mode == "simulated":
                raise ValueError("CLOCK_MODE must be real when APP_MODE=pilot")
        if self.agent_runs == "requests" and self.clock_mode == "real":
            raise ValueError("AGENT_RUNS must be worker when CLOCK_MODE=real")
        if self.session_secret == DEV_SECRET and not all(urlsplit(o).hostname in LOCAL for o in self.origins):
            raise ValueError("SESSION_SECRET must be set when ALLOWED_ORIGINS is not this machine")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
