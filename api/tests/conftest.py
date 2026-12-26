"""API tests run against a real PostgreSQL, migrated with Alembic, so the
migrations are tested too. Set TEST_DATABASE_URL to point elsewhere."""

import os

import pytest

API_KEY = "test-key-" + "x" * 32
CONNECTOR_KEY = "connector-key-" + "y" * 32
CRON_KEY = "cron-key-" + "z" * 32
OWNER_ID = 1  # the first user, created by migration 0015
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://postgres@localhost:5432/deutsch_test"
)
os.environ["API_KEY"] = API_KEY
os.environ["CORS_ORIGINS"] = "https://app.example"
os.environ["CONNECTOR_API_KEY"] = CONNECTOR_KEY
os.environ["CRON_API_KEY"] = CRON_KEY
os.environ["PUBLIC_HOST"] = "testserver"  # TestClient's Host header
os.environ["VAPID_SUBJECT"] = "mailto:test@example.com"


def _test_vapid_keys() -> None:
    # Fresh keys per run, so no private key (even a test one) sits in the repo.
    import base64

    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    key = ec.generate_private_key(ec.SECP256R1())
    pub = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    priv = key.private_numbers().private_value.to_bytes(32, "big")
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()  # noqa: E731
    os.environ["VAPID_PUBLIC_KEY"], os.environ["VAPID_PRIVATE_KEY"] = b64(pub), b64(priv)


_test_vapid_keys()

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.accounts import THROTTLES  # noqa: E402
from app.db import get_engine  # noqa: E402
from app.main import app  # noqa: E402
from app.routes import VOICE  # noqa: E402

HERE = os.path.dirname(__file__)


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    cfg = Config(os.path.join(HERE, "..", "alembic.ini"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    # The migration seeds the course plan. Start every test from empty tables
    # (the clean_tables fixture truncates after each one); tests that need the
    # plan ask for the `course` fixture.
    with get_engine().begin() as conn:
        conn.execute(
            text(
                "TRUNCATE units, unit_words, drill_topics, drills, missions, dialogues,"
                " grammar_chapters"
                " RESTART IDENTITY CASCADE"
            )
        )
    yield


@pytest.fixture(autouse=True)
def clean_tables():
    yield
    with get_engine().begin() as conn:
        conn.execute(
            text(
                "TRUNCATE words, mistakes, review_log, push_subscriptions,"
                " daily_activity, app_settings, grammar_chapters, units, unit_words,"
                " drill_topics, drills, missions, dialogues, aloud_answers, tts_clips"
                " RESTART IDENTITY CASCADE"
            )
        )
        # Keep the owner, as the migration created them.
        conn.execute(text("DELETE FROM users WHERE id <> 1"))
        conn.execute(text("DELETE FROM user_sessions"))
        conn.execute(text("UPDATE users SET username = 'owner', password_hash = NULL"))
        conn.execute(text("UPDATE site_settings SET signup_open = true"))
    for throttle in (*THROTTLES, VOICE):
        throttle.clear()


@pytest.fixture(scope="session")
def _test_client():
    # One client for the whole run: entering it runs the app's lifespan, and
    # the MCP session manager can only be started once per process.
    with TestClient(app) as c:
        yield c


@pytest.fixture
def client(_test_client):
    _test_client.headers["authorization"] = f"Bearer {API_KEY}"
    yield _test_client
    del _test_client.headers["authorization"]


@pytest.fixture
def anon(_test_client):
    return _test_client


def load_course_migration(name="0008_course_syllabus"):
    """A course migration module; its LESSONS list is seeded into the plan."""
    import importlib.util

    path = os.path.join(HERE, "..", "migrations", "versions", f"{name}.py")
    spec = importlib.util.spec_from_file_location("course_syllabus", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def course():
    """The real course plan, as the migrations seed it: lessons 1-23 learned."""
    from datetime import UTC, datetime

    from sqlalchemy.orm import Session

    from app.models import Unit, UnitProgress

    m = load_course_migration()
    a2 = load_course_migration("0011_a2_course")
    m.LESSONS, m.UNITS = m.LESSONS + a2.LESSONS, m.UNITS | a2.UNITS
    with Session(get_engine()) as db:
        for n, unit, title, grammar, goals, kind, rf, rt in m.LESSONS:
            level, unit_title = m.UNITS[unit]
            learned = n <= m.LEARNED_UP_TO
            row = Unit(
                position=n, title=title, level=level, unit_number=unit,
                unit_title=unit_title, grammar=grammar, goals=goals, kind=kind,
                review_from=rf, review_to=rt,
            )  # fmt: skip
            db.add(row)
            db.flush()
            if learned:
                db.add(
                    UnitProgress(
                        user_id=OWNER_ID, unit_id=row.id, learned_at=datetime.now(UTC),
                        learned_via="claude",
                    )
                )  # fmt: skip
        db.commit()
    return m
