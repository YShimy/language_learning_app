"""Natural voice: German speech from Google Cloud Text-to-Speech, cached.

The browser's built-in voice on iPhone sounds robotic, and the Claude app's
voice is not available to other apps. So the API speaks through Google's
neural voices instead, within the free tier:

- every clip is stored (``tts_clips``), so a word or sentence costs once;
- text is capped per request, and characters sent to Google are capped per
  month (``TTS_MONTHLY_CHARS``), so a bug or a leaked key cannot run up a bill;
- the key stays on the server. Without one the endpoint answers 503 and the
  app falls back to the phone's voice.
"""

import base64
import hashlib
import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import TtsClip

log = logging.getLogger(__name__)

API = "https://texttospeech.googleapis.com/v1"
LANGUAGE = "de-DE"
MAX_CHARS = 400
Gender = Literal["female", "male"]
# Best first. Chirp 3 HD is Google's most natural voice family; the others are
# fallbacks if a project or region does not offer it.
FAMILIES = ("Chirp3-HD", "Neural2", "Wavenet")


class TtsError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


@dataclass
class Clip:
    audio: bytes
    rate_applied: bool
    cached: bool


def _request(url: str, key: str, body: dict | None = None) -> dict:
    """One call to Google. The key travels in a header, never in the URL, so it
    cannot end up in a proxy or access log."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if body is not None else "GET")
    req.add_header("X-Goog-Api-Key", key)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        try:
            message = json.loads(e.read()).get("error", {}).get("message", "")
        except (ValueError, AttributeError):
            message = ""
        raise TtsError(e.code, message or e.reason) from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise TtsError(502, f"Google TTS unreachable: {e}") from None


def pick_voices(voices: list[dict]) -> dict[Gender, str]:
    """The best German voice for each gender from Google's voice list."""
    german = [v for v in voices if LANGUAGE in v.get("languageCodes", [])]

    def best(gender: str) -> str | None:
        for family in FAMILIES:
            names = sorted(
                v["name"] for v in german if family in v["name"] and v.get("ssmlGender") == gender
            )
            if names:
                return names[0]
        return None

    female, male = best("FEMALE"), best("MALE")
    if not (female or male):
        raise TtsError(502, "Google offers no German neural voice")
    return {"female": female or male, "male": male or female}  # type: ignore[dict-item]


_voices: dict[Gender, str] | None = None


def voice_for(gender: Gender, settings: Settings) -> str:
    global _voices
    override = settings.tts_voice_female if gender == "female" else settings.tts_voice_male
    if override:
        return override
    if _voices is None:
        listed = _request(
            f"{API}/voices?languageCode={LANGUAGE}", settings.google_tts_api_key or ""
        )
        _voices = pick_voices(listed.get("voices", []))
        log.info("tts voices: %s", _voices)
    return _voices[gender]


def clip_key(voice: str, rate: float, text: str) -> str:
    return hashlib.sha256(f"{voice}|{rate:.2f}|{text}".encode()).hexdigest()


def chars_this_month(db: Session, now: datetime) -> int:
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return (
        db.scalar(
            select(func.coalesce(func.sum(TtsClip.chars), 0)).where(TtsClip.created_at >= start)
        )
        or 0
    )


def synthesize(db: Session, settings: Settings, text: str, gender: Gender, rate: float) -> Clip:
    if not settings.tts_enabled:
        raise TtsError(503, "Natural voice is not set up")
    text = " ".join(text.split())
    if not text:
        raise TtsError(422, "Nothing to say")
    if len(text) > MAX_CHARS:
        raise TtsError(422, f"At most {MAX_CHARS} characters")
    rate = round(min(1.5, max(0.5, rate)) * 20) / 20  # steps of 0.05, so clips are reused

    voice = voice_for(gender, settings)
    key = clip_key(voice, rate, text)
    if (hit := db.get(TtsClip, key)) is not None:
        return Clip(hit.audio, hit.rate_applied, cached=True)

    now = datetime.now(UTC)
    if chars_this_month(db, now) + len(text) > settings.tts_monthly_chars:
        raise TtsError(429, "This month's natural-voice budget is used up")

    body = {
        "input": {"text": text},
        "voice": {"languageCode": LANGUAGE, "name": voice},
        "audioConfig": {"audioEncoding": "MP3", "speakingRate": rate},
    }
    rate_applied = True
    try:
        out = _request(f"{API}/text:synthesize", settings.google_tts_api_key or "", body)
    except TtsError as e:
        # Some voice families do not take a speaking rate. Ask again without it;
        # the app then slows the clip down itself.
        if e.status != 400 or rate == 1.0:
            raise
        del body["audioConfig"]["speakingRate"]
        out = _request(f"{API}/text:synthesize", settings.google_tts_api_key or "", body)
        rate_applied = False
    audio = base64.b64decode(out["audioContent"])
    db.add(
        TtsClip(
            key=key, voice=voice, rate=rate, rate_applied=rate_applied, chars=len(text), audio=audio
        )
    )
    try:
        db.commit()
    except IntegrityError:  # the same clip, stored by a parallel request a moment ago
        db.rollback()
    return Clip(audio, rate_applied, cached=False)
