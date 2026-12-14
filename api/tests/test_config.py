import pytest
from pydantic import ValidationError

from app.config import Settings, normalize_db_url


def test_refuses_short_or_missing_key(monkeypatch):
    monkeypatch.setenv("API_KEY", "too-short")
    with pytest.raises(ValidationError):
        Settings()
    monkeypatch.delenv("API_KEY")
    with pytest.raises(ValidationError):
        Settings()


def test_normalizes_host_database_urls():
    assert normalize_db_url("postgres://u:p@h/db?sslmode=require") == (
        "postgresql+psycopg://u:p@h/db?sslmode=require"
    )
    assert normalize_db_url("postgresql+psycopg://h/db") == "postgresql+psycopg://h/db"
