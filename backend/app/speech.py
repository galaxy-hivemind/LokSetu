"""Speech-to-text for voice complaints, via Sarvam AI (Marathi, Hindi, English).

Uses Sarvam's REST API (POST /speech-to-text with the `api-subscription-key` header). Verified
live with a Hindi WAV clip. Recordings made in a browser are WebM/Opus (or MP4 on Safari).
"""

import logging
from dataclasses import dataclass

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)
STT_URL = "https://api.sarvam.ai/speech-to-text"
_CODES = {"en": "en-IN", "hi": "hi-IN", "mr": "mr-IN"}


# Sarvam rejects content types that carry parameters (browsers send "audio/webm;codecs=opus").
_ACCEPTED = {
    "audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/wave", "audio/aac",
    "audio/ogg", "audio/opus", "audio/flac", "audio/mp4", "audio/x-m4a", "audio/amr",
    "audio/webm", "video/webm", "audio/aiff", "audio/x-aiff",
}  # fmt: skip


def clean_content_type(content_type: str) -> str:
    """Drop parameters like `;codecs=opus`; fall back to a generic type Sarvam accepts."""
    base = (content_type or "").split(";")[0].strip().lower()
    return base if base in _ACCEPTED else "application/octet-stream"


class SpeechUnavailable(RuntimeError):
    pass


@dataclass
class Transcript:
    text: str
    language: str | None  # en | hi | mr when detected


def transcribe(audio: bytes, filename: str, content_type: str, language: str | None) -> Transcript:
    s = get_settings()
    if not s.sarvam_api_key:
        raise SpeechUnavailable("Voice input needs SARVAM_API_KEY; use text input meanwhile")
    data = {"model": s.sarvam_stt_model, "language_code": _CODES.get(language or "", "unknown")}
    try:
        res = httpx.post(
            STT_URL,
            headers={"api-subscription-key": s.sarvam_api_key},
            data=data,
            files={"file": (filename, audio, clean_content_type(content_type))},
            timeout=60,
        )
    except httpx.HTTPError as exc:
        raise SpeechUnavailable(f"Speech-to-text request failed: {exc}") from exc
    if res.status_code >= 400:
        reason = _error_message(res)
        log.warning("Sarvam speech-to-text returned %s: %s", res.status_code, reason)
        raise SpeechUnavailable(f"Speech-to-text failed ({res.status_code}): {reason}")
    body = res.json()
    detected = (body.get("language_code") or "").split("-")[0] or None
    return Transcript(
        text=(body.get("transcript") or "").strip(),
        language=detected if detected in _CODES else None,
    )


def _error_message(res: httpx.Response) -> str:
    try:
        err = res.json().get("error", {})
        return str(err.get("message") if isinstance(err, dict) else err)[:200]
    except ValueError:
        return res.text[:200]
