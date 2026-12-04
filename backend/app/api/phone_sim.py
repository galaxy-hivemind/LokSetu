"""A browser phone for demos: the real phone-line handlers, with no telephone provider.

Nothing here is a second implementation of the call. Each request runs the same handler that a
Twilio webhook would reach, with the provider's signature check replaced by a per-IP rate limit and
a server-made call id. The reply (TwiML) is turned into JSON for the page, which plays the prompts,
shows the keypad and records the caller's voice. A real phone number only has to point at
`/telephony/voice`; this page is for people who do not have one to hand.
"""

import hashlib
import secrets
import xml.etree.ElementTree as ET

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app import telephony as T
from app.api import telephony as phone
from app.auth import public_rate_limit
from app.config import get_settings
from app.db import get_db

router = APIRouter(
    prefix="/telephony/sim",
    tags=["phone simulator"],
    dependencies=[Depends(public_rate_limit)],
)

MAX_AUDIO_BYTES = 5 * 1024 * 1024
SIM_PREFIX = "SIM"

HANDLERS = {
    "/telephony/again": phone._again,
    "/telephony/language": phone._language,
    "/telephony/menu": phone._menu,
    "/telephony/recorded": phone._recorded,
    "/telephony/confirm": phone._confirm,
    "/telephony/status-ref": phone._status_ref,
    "/telephony/status-code": phone._status_code,
    "/telephony/feedback": phone._feedback,
}


def _item(el: ET.Element) -> dict:
    match el.tag:
        case "Play":
            return {"type": "play", "url": el.text or ""}
        case "Say":
            return {"type": "say", "text": el.text or ""}
        case "Gather":
            return {
                "type": "gather",
                "action": el.get("action", ""),
                "digits": int(el.get("numDigits", "1")),
                "timeout": int(el.get("timeout", "8")),
                "items": [_item(c) for c in el],
            }
        case "Record":
            return {
                "type": "record",
                "action": el.get("action", ""),
                "max_seconds": int(el.get("maxLength", "60")),
            }
        case "Redirect":
            return {"type": "redirect", "action": el.text or ""}
        case "Hangup":
            return {"type": "hangup"}
    return {"type": "ignore"}


def _run(fn, db: Session, params: dict[str, str], audio: tuple[bytes, str, str] | None) -> dict:
    sim, clip = T.SIM.set(True), T.SIM_AUDIO.set(audio)
    try:
        res = fn(db, params)
    finally:
        T.SIM_AUDIO.reset(clip)
        T.SIM.reset(sim)
    root = ET.fromstring(res.body)
    return {"items": [i for i in map(_item, root) if i["type"] != "ignore"]}


def _caller(request: Request) -> str:
    ip = request.client.host if request.client else "unknown"
    return "sim-" + hashlib.sha256(ip.encode()).hexdigest()[:12]


@router.post("/start", summary="Dial the simulated helpline; returns the greeting")
def start(request: Request, db: Session = Depends(get_db)):
    if not get_settings().sarvam_api_key:
        raise HTTPException(503, "Voice is not set up on this server")
    sid = SIM_PREFIX + secrets.token_hex(12)
    out = _run(phone._incoming, db, {"CallSid": sid, "From": _caller(request)}, None)
    return {"call_sid": sid, **out}


@router.post("/step", summary="Press keys or speak; returns what the line says next")
async def step(
    request: Request,
    call_sid: str = Form(max_length=64),
    action: str = Form(max_length=64),
    digits: str | None = Form(default=None, pattern=r"^[0-9*#]{1,12}$"),
    duration: int = Form(default=0, ge=0, le=120),
    audio: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
):
    if not call_sid.startswith(SIM_PREFIX):
        raise HTTPException(422, "Not a simulated call")
    fn = HANDLERS.get(action)
    if fn is None:
        raise HTTPException(422, "Unknown step")
    params = {"CallSid": call_sid, "From": _caller(request)}
    if digits is not None:
        params["Digits"] = digits
    clip = None
    if action == "/telephony/recorded":
        data = await audio.read() if audio else b""
        if len(data) > MAX_AUDIO_BYTES:
            raise HTTPException(413, "That recording is too long")
        params["RecordingUrl"] = "simulator" if data else ""
        params["RecordingDuration"] = str(duration if data else 0)
        if data:
            clip = (data, audio.filename or "call.webm", audio.content_type or "audio/webm")
    return await run_in_threadpool(_run, fn, db, params, clip)
