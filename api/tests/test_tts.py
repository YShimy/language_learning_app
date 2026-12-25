"""Natural voice: the Google call is mocked, the cache and limits are real."""

import base64

import pytest

from app import tts
from app.config import get_settings
from app.main import app

VOICES = {
    "voices": [
        {"name": "de-DE-Standard-A", "languageCodes": ["de-DE"], "ssmlGender": "FEMALE"},
        {"name": "de-DE-Neural2-B", "languageCodes": ["de-DE"], "ssmlGender": "MALE"},
        {"name": "de-DE-Chirp3-HD-Kore", "languageCodes": ["de-DE"], "ssmlGender": "FEMALE"},
        {"name": "de-DE-Chirp3-HD-Aoede", "languageCodes": ["de-DE"], "ssmlGender": "FEMALE"},
        {"name": "de-DE-Chirp3-HD-Puck", "languageCodes": ["de-DE"], "ssmlGender": "MALE"},
        {"name": "en-US-Chirp3-HD-Zephyr", "languageCodes": ["en-US"], "ssmlGender": "FEMALE"},
    ]
}


@pytest.fixture
def google(monkeypatch):
    """Turn the natural voice on with a fake key and record calls to Google."""
    settings = get_settings().model_copy(update={"google_tts_api_key": "fake-key"})
    app.dependency_overrides[get_settings] = lambda: settings
    monkeypatch.setattr(tts, "_voices", None)
    calls: list[tuple[str, dict | None]] = []
    state = {"reject_rate": False}

    def fake(url: str, key: str, body: dict | None = None) -> dict:
        assert key == "fake-key"
        calls.append((url, body))
        if url.endswith("/voices?languageCode=de-DE"):
            return VOICES
        if state["reject_rate"] and "speakingRate" in body["audioConfig"]:
            raise tts.TtsError(400, "This voice does not support speaking rate")
        said = f"{body['voice']['name']}:{body['input']['text']}".encode()
        return {"audioContent": base64.b64encode(said).decode()}

    monkeypatch.setattr(tts, "_request", fake)
    yield calls, state, settings
    app.dependency_overrides.pop(get_settings, None)


def test_needs_the_api_key(anon):
    assert anon.post("/api/tts", json={"text": "Hallo"}).status_code == 401


def test_off_without_a_google_key(client):
    assert client.get("/api/tts/status").json() == {"enabled": False}
    assert client.post("/api/tts", json={"text": "Hallo"}).status_code == 503


def test_picks_the_best_german_voice_per_gender():
    assert tts.pick_voices(VOICES["voices"]) == {
        "female": "de-DE-Chirp3-HD-Aoede",
        "male": "de-DE-Chirp3-HD-Puck",
    }
    only_neural = [v for v in VOICES["voices"] if "Chirp3" not in v["name"]]
    assert tts.pick_voices(only_neural) == {"female": "de-DE-Neural2-B", "male": "de-DE-Neural2-B"}


def test_speaks_once_then_serves_the_cache(client, google):
    calls, _, _ = google
    assert client.get("/api/tts/status").json() == {"enabled": True}
    first = client.post("/api/tts", json={"text": "Guten  Morgen!", "rate": 0.83})
    assert first.status_code == 200
    assert first.headers["content-type"] == "audio/mpeg"
    assert first.content == b"de-DE-Chirp3-HD-Aoede:Guten Morgen!"
    assert first.headers["x-tts-cached"] == "0"
    assert first.headers["x-tts-rate-applied"] == "1"
    synth = [b for u, b in calls if u.endswith(":synthesize")]
    assert synth[0]["audioConfig"]["speakingRate"] == 0.85  # rounded to a 0.05 step

    again = client.post("/api/tts", json={"text": "Guten Morgen!", "rate": 0.85})
    assert again.headers["x-tts-cached"] == "1"
    assert again.content == first.content
    assert len([u for u, _ in calls if u.endswith(":synthesize")]) == 1

    male = client.post("/api/tts", json={"text": "Guten Morgen!", "gender": "male", "rate": 0.85})
    assert male.content == b"de-DE-Chirp3-HD-Puck:Guten Morgen!"


def test_voice_without_rate_support_falls_back(client, google):
    _, state, _ = google
    state["reject_rate"] = True
    r = client.post("/api/tts", json={"text": "Danke", "rate": 0.8})
    assert r.status_code == 200
    assert r.headers["x-tts-rate-applied"] == "0"


def test_limits_text_and_monthly_budget(client, google):
    _, _, settings = google
    assert client.post("/api/tts", json={"text": "a" * 401}).status_code == 422
    settings.tts_monthly_chars = 10
    assert client.post("/api/tts", json={"text": "Hallo"}).status_code == 200
    assert client.post("/api/tts", json={"text": "Tschüss!"}).status_code == 429
    # Clips already stored are still served.
    assert client.post("/api/tts", json={"text": "Hallo"}).status_code == 200


def test_google_errors_pass_through(client, google, monkeypatch):
    def down(url, key, body=None):
        raise tts.TtsError(502, "Google TTS unreachable")

    monkeypatch.setattr(tts, "_request", down)
    assert client.post("/api/tts", json={"text": "Hallo"}).status_code == 502
