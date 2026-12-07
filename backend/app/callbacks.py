"""Calling the citizen back when the work on their phone complaint is finished, or it is closed.

Someone who filed by phone may have no internet and no app, so a WhatsApp-style notification can
miss them. When the department marks the work done, LokSetu rings them, says so in their language
and asks them to press 1 (solved) or 2 (not solved). Their answer goes through the same
confirm/dispute path as the website: 1 lets the case close, 2 reopens and escalates it.
If an officer closes the case directly, without asking the citizen first, LokSetu also calls:
1 records that the citizen agrees, 2 reopens and escalates it.

How the call reaches them
- A real phone line (Twilio with TWILIO_PHONE_NUMBER set) and a real caller number: the call is
  placed through the provider, which then fetches `/telephony/callback`.
- The browser phone (`/phone-demo`): the call waits as PENDING and that browser's phone rings the
  next time it checks in. It is matched by the same keyed hash the line uses for rate limiting.

The AI only asks. It never decides the problem is solved: closing needs the citizen's own key 1.
"""

import logging

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.config import get_settings
from app.models import Actor, CallSession, Grievance, OutboundCall
from app.observability import observe
from app.schemas import ActorContext

log = logging.getLogger(__name__)

CALLBACK_MODEL = "phone-callback-v1"
TWILIO_CALLS = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json"
WAITING = ("PENDING", "PLACED")
# What each kind of call is about, and the case status it needs when answered.
PURPOSES = {"WORK_DONE": "RESOLVED_PENDING_CONFIRMATION", "CLOSED": "CLOSED"}


def _caller_hash(db: Session, g: Grievance) -> str | None:
    """The hash of the number the complaint was phoned in from (never the number itself)."""
    sess = db.scalar(
        select(CallSession)
        .where(CallSession.grievance_ref == g.ref_no)
        .order_by(CallSession.id.desc())
        .limit(1)
    )
    return sess.caller_hash if sess else None


def _place_real_call(oc: OutboundCall, g: Grievance) -> str | None:
    """Ask the provider to ring the caller. None when there is no real line or no real number."""
    s = get_settings()
    to = (g.citizen_contact or "").strip()
    if not (
        s.twilio_account_sid
        and s.twilio_auth_token
        and s.twilio_phone_number
        and s.public_api_url
        and to.startswith("+")
    ):
        return None
    try:
        r = httpx.post(
            TWILIO_CALLS.format(sid=s.twilio_account_sid),
            data={
                "To": to,
                "From": s.twilio_phone_number,
                "Url": f"{s.public_api_url.rstrip('/')}/telephony/callback?oc={oc.id}",
                "Method": "POST",
            },
            auth=(s.twilio_account_sid, s.twilio_auth_token),
            timeout=10,
        )
        r.raise_for_status()
        return str(r.json().get("sid") or "placed")
    except (httpx.HTTPError, ValueError):
        log.exception("Could not place the call-back for %s", g.ref_no)
        return ""


@observe(name="phone-callback", as_type="tool", capture_input=False, capture_output=False)
def call_citizen(db: Session, g: Grievance, purpose: str = "WORK_DONE") -> OutboundCall | None:
    """Work finished (WORK_DONE) or case closed by an officer (CLOSED): call a phone complainant."""
    if purpose not in PURPOSES:
        raise ValueError(f"Unknown call purpose {purpose}")
    if g.channel != "phone":
        return None
    who = _caller_hash(db, g)
    if who is None:
        return None
    for old in db.scalars(
        select(OutboundCall).where(
            OutboundCall.grievance_id == g.id, OutboundCall.status.in_(WAITING)
        )
    ):
        old.status = "SUPERSEDED"
    oc = OutboundCall(grievance_id=g.id, caller_hash=who, purpose=purpose)
    db.add(oc)
    db.flush()
    placed = _place_real_call(oc, g)
    if placed:
        oc.status, oc.provider_sid = "PLACED", placed
    elif placed == "":
        oc.status = "FAILED"
    via = "phone network" if placed else "browser phone" if placed is None else "failed"
    audit.record(
        db,
        ActorContext(
            actor=Actor.AI_SYSTEM,
            model=CALLBACK_MODEL,
            confidence=1.0,
            reasoning=(
                "The work was marked finished and this complaint came in by phone, so the "
                "citizen is called to say so and asked to press 1 if solved or 2 if not. "
                "The case closes only on their own confirmation."
                if purpose == "WORK_DONE"
                else "An officer closed this phone complaint without the citizen's confirmation, "
                "so the citizen is called to say so. Pressing 2 reopens and escalates it."
            ),
        ),
        "phone_callback",
        g.id,
        after={"call_id": oc.id, "purpose": purpose, "via": via, "status": oc.status},
    )
    db.commit()
    return oc
