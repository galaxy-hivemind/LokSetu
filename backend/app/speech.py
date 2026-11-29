"""Speech-to-text for voice complaints, via Sarvam AI (Marathi, Hindi, English).

The request shape follows Sarvam's public REST API (POST /speech-to-text with the
`api-subscription-key` header). It has not been exercised against the live service from this
repo yet, so treat the first real call as a smoke test.
"""

from dataclasses import dataclass

import httpx

from app.config import get_settings

STT_URL = "https://api.sarvam.ai/speech-to-text"
_CODES = {"en": "en-IN", "hi": "hi-IN", "mr": "mr-IN"}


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
            files={"file": (filename, audio, content_type)},
            timeout=60,
        )
        res.raise_for_status()
    except httpx.HTTPError as exc:
        raise SpeechUnavailable(f"Speech-to-text request failed: {exc}") from exc
    body = res.json()
    detected = (body.get("language_code") or "").split("-")[0] or None
    return Transcript(
        text=(body.get("transcript") or "").strip(),
        language=detected if detected in _CODES else None,
    )
