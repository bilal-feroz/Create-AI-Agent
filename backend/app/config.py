"""Settings read from the environment. Nothing here has a production default secret."""

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://aftershow:aftershow@127.0.0.1:5433/aftershow"
    app_mode: Literal["demo", "pilot"] = "demo"
    clock_mode: Literal["simulated", "real"] = "simulated"

    llm_mode: Literal["fixture", "live"] = "fixture"
    llm_provider: Literal["anthropic"] = "anthropic"
    llm_model: str = "claude-opus-5-6"
    llm_api_key: str = ""
    llm_timeout_seconds: float = 30.0

    session_secret: str = DEV_SECRET
    session_ttl_minutes: int = 720
    allowed_origins: str = "http://localhost:3000"
    log_level: str = "INFO"

    worker_poll_seconds: float = 0.5
    worker_lease_seconds: int = 30

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @model_validator(mode="after")
    def refuse_unsafe_pilot(self) -> "Settings":
        if self.app_mode == "pilot":
            if self.session_secret == DEV_SECRET:
                raise ValueError("SESSION_SECRET must be set when APP_MODE=pilot")
            if self.clock_mode == "simulated":
                raise ValueError("CLOCK_MODE must be real when APP_MODE=pilot")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
