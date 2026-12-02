"""Application settings loaded from environment variables (and an optional .env file)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: Literal["local", "test", "production"] = "local"
    app_name: str = "LMS API"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://lms:lms@localhost:5432/lms"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: SecretStr = Field(min_length=32)
    jwt_issuer: str = "lms-api"
    jwt_audience: str = "lms"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 7
    password_change_token_ttl_minutes: int = 10

    refresh_cookie_name: str = "lms_refresh"
    refresh_cookie_secure: bool = True
    cors_origins: list[str] = ["http://localhost:5173"]

    login_max_failures: int = 5
    login_lockout_minutes: int = 15
    login_rate_per_ip_per_minute: int = 20
    login_rate_per_identifier_per_minute: int = 10

    permission_cache_ttl_seconds: int = 300

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        if self.env == "production" and not self.refresh_cookie_secure:
            raise ValueError("REFRESH_COOKIE_SECURE must be true in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
