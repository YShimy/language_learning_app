"""Settings come only from environment variables, so the same image runs
locally, in CI and on any host (12-factor config)."""

import re
from functools import lru_cache
from urllib.parse import urlsplit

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


# What py_vapid (used by pywebpush) accepts as the JWT "sub" claim: a mailto:
# address, or a bare https origin. It rejects an https URL with a path.
_VAPID_SUBJECT = re.compile(r"^(mailto:[^@\s]+@[^@\s]+\.[^@\s]+|https://[\w.-]+\.[\w-]+(:\d+)?)$")


def normalize_vapid_subject(value: str | None) -> str | None:
    """Turn common ways of writing the VAPID contact into a form py_vapid accepts:
    a bare address gets mailto:, and an https URL is cut down to its origin."""
    if value is None or not value.strip():
        return None
    value = value.strip()
    if "@" in value and ":" not in value:
        return "mailto:" + value
    if value.lower().startswith("https://"):
        return "https://" + urlsplit(value).netloc
    return value


def vapid_subject_ok(value: str | None) -> bool:
    return bool(value and _VAPID_SUBJECT.match(value))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    database_url: str
    # Shared secret for the single user. Fail closed: no key, no start.
    api_key: str = Field(min_length=MIN_KEY_LENGTH)
    # Optional second key for the Claude connector. If unset, API_KEY works there too.
    connector_api_key: str | None = Field(default=None, min_length=MIN_KEY_LENGTH)
    # Optional key for an external scheduler (cron-job.org). It is accepted only
    # on POST /api/push/send-reminders, so a leak there cannot read your data.
    cron_api_key: str | None = Field(default=None, min_length=MIN_KEY_LENGTH)
    # Hostname clients use to reach the API, for the MCP Host-header check.
    # Falls back to Render's RENDER_EXTERNAL_HOSTNAME, then localhost.
    public_host: str | None = None
    render_external_hostname: str | None = None
    # Web Push (VAPID). Reminders are off unless all three are set.
    # Generate a key pair with: python -m app.push --generate-keys
    vapid_public_key: str | None = None
    vapid_private_key: str | None = None
    vapid_subject: str | None = None  # "mailto:you@example.com" or an https URL
    # Natural voice (Google Cloud Text-to-Speech). Off unless the key is set;
    # the app then uses the phone's own voice. Restrict the key to that API.
    google_tts_api_key: str | None = None
    # Optional exact voice names; by default the best German voice per gender
    # is looked up from Google's list (Chirp 3 HD, then Neural2, then WaveNet).
    tts_voice_female: str | None = None
    tts_voice_male: str | None = None
    # Characters sent to Google per calendar month (UTC), cached clips not
    # counted. The free tier is 1M a month; this stops well short of it.
    tts_monthly_chars: int = 600_000
    # Browser origins allowed to call the API, comma-separated.
    cors_origins: str = "http://localhost:5173"

    @field_validator("database_url")
    @classmethod
    def _driver(cls, url: str) -> str:
        return normalize_db_url(url)

    @field_validator("vapid_subject")
    @classmethod
    def _vapid_subject(cls, value: str | None) -> str | None:
        return normalize_vapid_subject(value)

    @property
    def host(self) -> str:
        return self.public_host or self.render_external_hostname or "localhost"

    @property
    def push_enabled(self) -> bool:
        return bool(self.vapid_public_key and self.vapid_private_key and self.vapid_subject)

    @property
    def tts_enabled(self) -> bool:
        return bool(self.google_tts_api_key)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
