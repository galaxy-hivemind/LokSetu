"""Speech for voice complaints, via Sarvam AI (Marathi, Hindi, English).

Speech-to-text brings complaints in; text-to-speech reads replies aloud.

Uses Sarvam's REST API (POST /speech-to-text with the `api-subscription-key` header). Verified
live with a Hindi WAV clip. Recordings made in a browser are WebM/Opus (or MP4 on Safari).
"""

import base64
import logging
from dataclasses import dataclass

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)
STT_URL = "https://api.sarvam.ai/speech-to-text"
TTS_URL = "https://api.sarvam.ai/text-to-speech"
MAX_SPOKEN_CHARS = 500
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


def synthesize(text: str, language: str) -> bytes:
    """Speak `text` in en/hi/mr with Sarvam's Bulbul voice; returns WAV bytes.

    Only short assistant replies are sent (never an access code or contact detail: callers pass
    chat replies, and the length is capped), and nothing is stored.
    """
    s = get_settings()
    if not s.sarvam_api_key:
        raise SpeechUnavailable("Spoken replies need SARVAM_API_KEY")
    text = " ".join(text.split())[:MAX_SPOKEN_CHARS]
    if not text:
        raise SpeechUnavailable("Nothing to speak")
    try:
        res = httpx.post(
            TTS_URL,
            headers={"api-subscription-key": s.sarvam_api_key},
            json={
                "text": text,
                "target_language_code": _CODES.get(language, "en-IN"),
                "speaker": s.sarvam_tts_speaker,
                "model": s.sarvam_tts_model,
            },
            timeout=30,
        )
    except httpx.HTTPError as exc:
        raise SpeechUnavailable(f"Text-to-speech request failed: {exc}") from exc
    if res.status_code >= 400:
        reason = _error_message(res)
        log.warning("Sarvam text-to-speech returned %s: %s", res.status_code, reason)
        raise SpeechUnavailable(f"Text-to-speech failed ({res.status_code}): {reason}")
    try:
        return base64.b64decode(res.json()["audios"][0])
    except (KeyError, IndexError, ValueError) as exc:
        raise SpeechUnavailable("Text-to-speech returned no audio") from exc
