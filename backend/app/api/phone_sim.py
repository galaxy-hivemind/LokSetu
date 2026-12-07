"""A browser phone for demos: the real phone-line handlers, with no telephone provider.

Nothing here is a second implementation of the call. Each request runs the same handler that a
Twilio webhook would reach, with the provider's signature check replaced by a per-IP rate limit and
a server-made call id. The reply (TwiML) is turned into JSON for the page, which plays the prompts,
shows the keypad and records the caller's voice. A real phone number only has to point at
`/telephony/voice`; this page is for people who do not have one to hand.

The browser keeps a random device id, which stands in for the caller's number. It lets LokSetu
call that same browser back when the work on its complaint is finished (`/incoming`, `/answer`).
"""

import hashlib
import re
import secrets
import xml.etree.ElementTree as ET
from datetime import timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import telephony as T
from app.api import telephony as phone
from app.auth import public_rate_limit
from app.config import get_settings
from app.db import get_db
from app.models import Department, Grievance, OutboundCall, utcnow

router = APIRouter(
    prefix="/telephony/sim",
    tags=["phone simulator"],
    dependencies=[Depends(public_rate_limit)],
)

MAX_AUDIO_BYTES = 5 * 1024 * 1024
SIM_PREFIX = "SIM"
DEVICE = re.compile(r"[a-f0-9]{32}")
RING_FOR = timedelta(hours=24)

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


def _caller(request: Request, device: str | None = None) -> str:
    """The simulated caller's "number": the browser's device id, or failing that its IP."""
    if device and DEVICE.fullmatch(device):
        return "sim-" + hashlib.sha256(f"device:{device}".encode()).hexdigest()[:16]
    ip = request.client.host if request.client else "unknown"
    return "sim-" + hashlib.sha256(ip.encode()).hexdigest()[:12]


@router.post("/start", summary="Dial the simulated helpline; returns the greeting")
def start(
    request: Request,
    device: str | None = Form(default=None, max_length=64),
    db: Session = Depends(get_db),
):
    if not get_settings().sarvam_api_key:
        raise HTTPException(503, "Voice is not set up on this server")
    sid = SIM_PREFIX + secrets.token_hex(12)
    out = _run(phone._incoming, db, {"CallSid": sid, "From": _caller(request, device)}, None)
    return {"call_sid": sid, **out}


def _ringing(db: Session, request: Request, device: str) -> OutboundCall | None:
    """The newest call LokSetu is waiting to make to this browser, if any."""
    who = phone._caller_hash(_caller(request, device))
    return db.scalar(
        select(OutboundCall)
        .where(
            OutboundCall.caller_hash == who,
            OutboundCall.status == "PENDING",
            OutboundCall.created_at > utcnow() - RING_FOR,
        )
        .order_by(OutboundCall.id.desc())
        .limit(1)
    )


@router.post("/incoming", summary="Is LokSetu calling this browser phone?")
def incoming(
    request: Request,
    device: str = Form(max_length=64),
    db: Session = Depends(get_db),
):
    oc = _ringing(db, request, device)
    if oc is None:
        return {"call": None}
    g = db.get(Grievance, oc.grievance_id)
    dept = db.get(Department, g.department_id) if g else None
    return {
        "call": {
            "id": oc.id,
            "ref_no": g.ref_no if g else "",
            "purpose": oc.purpose,
            "department": dept.department_name if dept else "",
        }
    }


@router.post("/answer", summary="Pick up LokSetu's call, or decline it")
def answer(
    request: Request,
    call_id: int = Form(),
    device: str = Form(max_length=64),
    decline: bool = Form(default=False),
    db: Session = Depends(get_db),
):
    oc = _ringing(db, request, device)
    if oc is None or oc.id != call_id:
        raise HTTPException(404, "That call is no longer ringing")
    if decline:
        oc.status = "DECLINED"
        db.commit()
        return {"call_sid": None, "items": []}
    if not get_settings().sarvam_api_key:
        raise HTTPException(503, "Voice is not set up on this server")
    sid = SIM_PREFIX + secrets.token_hex(12)
    params = {"CallSid": sid, "From": _caller(request, device)}
    out = _run(lambda d, p: phone._callback(d, p, call_id), db, params, None)
    return {"call_sid": sid, **out}


@router.post("/step", summary="Press keys or speak; returns what the line says next")
async def step(
    request: Request,
    call_sid: str = Form(max_length=64),
    action: str = Form(max_length=64),
    digits: str | None = Form(default=None, pattern=r"^[0-9*#]{1,12}$"),
    device: str | None = Form(default=None, max_length=64),
    duration: int = Form(default=0, ge=0, le=120),
    audio: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
):
    if not call_sid.startswith(SIM_PREFIX):
        raise HTTPException(422, "Not a simulated call")
    fn = HANDLERS.get(action)
    if fn is None:
        raise HTTPException(422, "Unknown step")
    params = {"CallSid": call_sid, "From": _caller(request, device)}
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
