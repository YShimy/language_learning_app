import pytest
from pydantic import ValidationError

from app.config import Settings, normalize_db_url, normalize_vapid_subject, vapid_subject_ok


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


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("mailto:me@example.com", "mailto:me@example.com"),
        (" me@example.com ", "mailto:me@example.com"),
        # py_vapid rejects an https "sub" with a path; this value broke reminders in production.
        ("https://github.com/YShimy/language_learning_app", "https://github.com"),
        ("https://example.com", "https://example.com"),
        ("", None),
    ],
)
def test_normalizes_vapid_subject(raw, expected):
    assert normalize_vapid_subject(raw) == expected
    assert vapid_subject_ok(expected) == (expected is not None)


def test_rejects_unusable_vapid_subject():
    assert not vapid_subject_ok("http://example.com")
    assert not vapid_subject_ok("mailto:nobody")
