"""Settings come only from environment variables, so the same image runs
locally, in CI and on any host (12-factor config)."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_KEY_LENGTH = 32


def normalize_db_url(url: str) -> str:
    """Hosts (Neon, Render) hand out postgres:// or postgresql:// URLs.
    SQLAlchemy would pick psycopg2 for those; we ship psycopg 3."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    database_url: str
    # Shared secret for the single user. Fail closed: no key, no start.
    api_key: str = Field(min_length=MIN_KEY_LENGTH)
    # Browser origins allowed to call the API, comma-separated.
    cors_origins: str = "http://localhost:5173"

    @field_validator("database_url")
    @classmethod
    def _driver(cls, url: str) -> str:
        return normalize_db_url(url)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
