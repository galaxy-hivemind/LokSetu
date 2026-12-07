"""The browser phone simulator runs the real call handlers, with no telephone provider set up."""

from urllib.parse import parse_qs, unquote, urlparse

import pytest
from sqlalchemy import select

from app import speech
from app.config import get_settings
from app.db import SessionLocal
from app.models import Grievance

ROAD = "There is a big pothole on the main road in Ardhapur, vehicles are getting damaged"


@pytest.fixture(autouse=True)
def sim(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "twilio_auth_token", None)  # no provider: the simulator must still work
    monkeypatch.setattr(s, "public_api_url", None)
    monkeypatch.setattr(s, "sarvam_api_key", "test-key")
    monkeypatch.setattr(s, "public_rate_limit_per_minute", 0)
    monkeypatch.setattr(s, "phone_calls_per_hour", 1000)  # these tests all dial from one phone


def _flat(items):
    for i in items:
        yield i
        yield from _flat(i.get("items", []))


def said(out) -> str:
    texts = []
    for i in _flat(out["items"]):
        if i["type"] == "play":
            texts.append(unquote(parse_qs(urlparse(i["url"]).query)["t"][0]))
    return " ".join(texts)


def step(anon, sid, action, **fields):
    files = (
        {"audio": ("call.webm", fields.pop("audio"), "audio/webm")} if "audio" in fields else None
    )
    res = anon.post(
        "/telephony/sim/step", data={"call_sid": sid, "action": action, **fields}, files=files
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_dialling_greets_in_three_languages_with_relative_links(anon):
    out = anon.post("/telephony/sim/start").json()
    assert out["call_sid"].startswith("SIM")
    gather = next(i for i in out["items"] if i["type"] == "gather")
    assert gather["action"] == "/telephony/language" and gather["digits"] == 1
    plays = [i for i in gather["items"] if i["type"] == "play"]
    assert len(plays) == 3 and all(p["url"].startswith("/telephony/tts?") for p in plays)


def test_full_complaint_by_simulated_call(anon, monkeypatch):
    monkeypatch.setattr(
        speech, "transcribe", lambda *a, **k: speech.Transcript(text=ROAD, language=None)
    )
    sid = anon.post("/telephony/sim/start").json()["call_sid"]
    step(anon, sid, "/telephony/language", digits="3")
    out = step(anon, sid, "/telephony/menu", digits="1")
    assert any(i["type"] == "record" for i in out["items"])
    out = step(anon, sid, "/telephony/recorded", audio=b"voice", duration="8")
    if not any(i["type"] == "gather" and i["action"] == "/telephony/confirm" for i in out["items"]):
        out = step(anon, sid, "/telephony/recorded", audio=b"voice", duration="8")
    assert any(i["action"] == "/telephony/confirm" for i in out["items"] if i["type"] == "gather")
    out = step(anon, sid, "/telephony/confirm", digits="1")
    assert any(i["type"] == "hangup" for i in out["items"])
    assert "complaint number" in said(out).lower() or "secret code" in said(out).lower()
    with SessionLocal() as db:
        g = db.scalars(select(Grievance).order_by(Grievance.id.desc())).first()
    assert g.channel == "phone"
    assert g.citizen_contact is None  # a pseudonymous caller id is never stored as a contact


def test_simulator_cannot_drive_real_provider_calls_or_unknown_steps(anon):
    bad = anon.post("/telephony/sim/step", data={"call_sid": "CA123", "action": "/telephony/menu"})
    assert bad.status_code == 422
    bad = anon.post("/telephony/sim/step", data={"call_sid": "SIMx", "action": "/health"})
    assert bad.status_code == 422
    bad = anon.post(
        "/telephony/sim/step",
        data={"call_sid": "SIMx", "action": "/telephony/menu", "digits": "abc"},
    )
    assert bad.status_code == 422


def test_real_webhooks_still_need_the_provider(anon):
    # Running the simulator must not have loosened the signed webhooks.
    assert anon.post("/telephony/voice", data={"CallSid": "CA1"}).status_code == 503


# ---------------------------------------------------------------- LokSetu calls the citizen back

DEVICE = "0123456789abcdef0123456789abcdef"
OTHER = "fedcba9876543210fedcba9876543210"


def _file_by_phone(anon, monkeypatch, device=DEVICE) -> str:
    monkeypatch.setattr(
        speech, "transcribe", lambda *a, **k: speech.Transcript(text=ROAD, language=None)
    )
    sid = anon.post("/telephony/sim/start", data={"device": device}).json()["call_sid"]
    step(anon, sid, "/telephony/language", digits="3", device=device)
    step(anon, sid, "/telephony/menu", digits="1", device=device)
    out = step(anon, sid, "/telephony/recorded", audio=b"voice", duration="8", device=device)
    if not any(i["type"] == "gather" and i["action"] == "/telephony/confirm" for i in out["items"]):
        step(anon, sid, "/telephony/recorded", audio=b"voice", duration="8", device=device)
    step(anon, sid, "/telephony/confirm", digits="1", device=device)
    with SessionLocal() as db:
        return db.scalars(select(Grievance).order_by(Grievance.id.desc())).first().ref_no


def _mark_work_done(ref_no: str) -> None:
    from app import actions
    from app.models import Actor, Status
    from app.schemas import ActorContext

    officer = ActorContext(actor=Actor.HUMAN_OFFICER, actor_id="test-officer")
    with SessionLocal() as db:
        g = db.scalar(select(Grievance).where(Grievance.ref_no == ref_no))
        g.status = Status.IN_PROGRESS  # the officer has already picked it up
        db.commit()
        actions.update_status(
            db, g, Status.RESOLVED_PENDING_CONFIRMATION, officer, "Pothole filled"
        )


def _ring(anon, device=DEVICE):
    res = anon.post("/telephony/sim/incoming", data={"device": device})
    assert res.status_code == 200, res.text
    return res.json()["call"]


def test_work_done_rings_the_browser_phone_and_key_1_confirms(anon, monkeypatch):
    from app.models import AuditLog, Status

    ref = _file_by_phone(anon, monkeypatch)
    assert _ring(anon) is None  # nothing to say yet
    _mark_work_done(ref)
    assert _ring(anon, OTHER) is None  # only the phone it was filed from rings
    call = _ring(anon)
    assert call and call["ref_no"] == ref

    res = anon.post("/telephony/sim/answer", data={"call_id": call["id"], "device": DEVICE})
    assert res.status_code == 200, res.text
    out = res.json()
    spoken = said(out).lower()
    assert "work is finished" in spoken and ", ".join(ref.rsplit("-", 1)[-1]) in spoken
    assert any(i["type"] == "gather" and i["action"] == "/telephony/feedback" for i in out["items"])
    assert _ring(anon) is None  # answered: it stops ringing

    out = step(anon, out["call_sid"], "/telephony/feedback", digits="1", device=DEVICE)
    assert any(i["type"] == "hangup" for i in out["items"])
    with SessionLocal() as db:
        g = db.scalar(select(Grievance).where(Grievance.ref_no == ref))
        assert g.status in (Status.CLOSED, Status.RESOLVED_PENDING_CONFIRMATION)
        actions_done = {
            a.action for a in db.scalars(select(AuditLog).where(AuditLog.grievance_id == g.id))
        }
        entry = db.scalar(
            select(AuditLog).where(
                AuditLog.grievance_id == g.id, AuditLog.action == "phone_callback"
            )
        )
    assert "citizen_confirm" in actions_done
    assert entry.actor == "AI_SYSTEM" and entry.model and entry.reasoning


def test_key_2_on_the_call_back_reopens(anon, monkeypatch):
    from app.models import Status

    ref = _file_by_phone(anon, monkeypatch)
    _mark_work_done(ref)
    call = _ring(anon)
    out = anon.post("/telephony/sim/answer", data={"call_id": call["id"], "device": DEVICE}).json()
    step(anon, out["call_sid"], "/telephony/feedback", digits="2", device=DEVICE)
    with SessionLocal() as db:
        g = db.scalar(select(Grievance).where(Grievance.ref_no == ref))
    assert g.status == Status.REOPENED


def test_declined_call_back_stops_ringing_and_other_devices_cannot_answer(anon, monkeypatch):
    ref = _file_by_phone(anon, monkeypatch)
    _mark_work_done(ref)
    call = _ring(anon)
    stolen = anon.post("/telephony/sim/answer", data={"call_id": call["id"], "device": OTHER})
    assert stolen.status_code == 404
    res = anon.post(
        "/telephony/sim/answer", data={"call_id": call["id"], "device": DEVICE, "decline": "true"}
    )
    assert res.status_code == 200
    assert _ring(anon) is None


def test_web_complaints_get_no_phone_call(make_grievance, anon):
    from app.models import OutboundCall

    g = make_grievance()
    _mark_work_done(g["ref_no"])
    with SessionLocal() as db:
        n = db.scalars(select(OutboundCall).where(OutboundCall.grievance_id == g["id"])).all()
    assert n == []


# ---------------------------------------------------- complaint numbers typed without LS-2026-


@pytest.mark.parametrize(
    "typed",
    ["{tail}", "{short}", "ls-{year}-{tail}", "LS{year}{tail}", "{year}-{short}", " {tail} "],
)
def test_citizens_can_track_with_just_the_digits(typed, make_grievance, anon):
    from tests.conftest import access_code

    g = make_grievance()
    _, year, tail = g["ref_no"].split("-")
    ref = typed.format(year=year, tail=tail, short=str(int(tail)))
    res = anon.get(f"/grievances/{ref.strip()}/timeline", params={"code": access_code(g["ref_no"])})
    assert res.status_code == 200, res.text
    assert res.json()["ref_no"] == g["ref_no"]


def test_short_number_still_needs_the_right_code(make_grievance, anon):
    g = make_grievance()
    tail = g["ref_no"].rsplit("-", 1)[-1]
    assert anon.get(f"/grievances/{tail}/timeline", params={"code": "WRONG1"}).status_code == 404


def _officer_closes(ref_no: str) -> None:
    from app import actions
    from app.models import Actor, Status
    from app.schemas import ActorContext

    officer = ActorContext(actor=Actor.HUMAN_OFFICER, actor_id="test-officer")
    with SessionLocal() as db:
        g = db.scalar(select(Grievance).where(Grievance.ref_no == ref_no))
        g.status = Status.IN_PROGRESS
        db.commit()
        actions.update_status(db, g, Status.CLOSED, officer, "Closed by the officer")


def test_officer_closing_directly_also_rings_and_1_records_agreement(anon, monkeypatch):
    from app.models import AuditLog, Status

    ref = _file_by_phone(anon, monkeypatch)
    _officer_closes(ref)
    call = _ring(anon)
    assert call and call["ref_no"] == ref and call["purpose"] == "CLOSED"
    out = anon.post("/telephony/sim/answer", data={"call_id": call["id"], "device": DEVICE}).json()
    assert "closed it as resolved" in said(out).lower()
    out = step(anon, out["call_sid"], "/telephony/feedback", digits="1", device=DEVICE)
    assert "stays closed" in said(out).lower()
    with SessionLocal() as db:
        g = db.scalar(select(Grievance).where(Grievance.ref_no == ref))
        assert g.status == Status.CLOSED and g.citizen_confirmed
        entry = db.scalar(
            select(AuditLog).where(
                AuditLog.grievance_id == g.id, AuditLog.action == "phone_callback"
            )
        )
    assert entry.after["purpose"] == "CLOSED" and entry.actor == "AI_SYSTEM"


def test_key_2_after_an_officer_closed_it_reopens(anon, monkeypatch):
    from app.models import Status

    ref = _file_by_phone(anon, monkeypatch)
    _officer_closes(ref)
    call = _ring(anon)
    out = anon.post("/telephony/sim/answer", data={"call_id": call["id"], "device": DEVICE}).json()
    step(anon, out["call_sid"], "/telephony/feedback", digits="2", device=DEVICE)
    with SessionLocal() as db:
        g = db.scalar(select(Grievance).where(Grievance.ref_no == ref))
    assert g.status == Status.REOPENED


def test_closing_after_the_work_done_call_replaces_it(anon, monkeypatch):
    from app import actions
    from app.models import Actor, Status
    from app.schemas import ActorContext

    ref = _file_by_phone(anon, monkeypatch)
    _mark_work_done(ref)
    first = _ring(anon)
    with SessionLocal() as db:
        g = db.scalar(select(Grievance).where(Grievance.ref_no == ref))
        officer = ActorContext(actor=Actor.HUMAN_OFFICER, actor_id="test-officer")
        actions.update_status(db, g, Status.CLOSED, officer, "Closing")
    second = _ring(anon)
    assert second["purpose"] == "CLOSED" and second["id"] != first["id"]


def test_no_close_call_once_the_citizen_has_confirmed(anon, monkeypatch):
    from app.models import OutboundCall

    ref = _file_by_phone(anon, monkeypatch)
    _mark_work_done(ref)
    call = _ring(anon)
    out = anon.post("/telephony/sim/answer", data={"call_id": call["id"], "device": DEVICE}).json()
    step(anon, out["call_sid"], "/telephony/feedback", digits="1", device=DEVICE)
    assert (_ring(anon) or {}).get("ref_no") != ref  # nothing more about this complaint
    with SessionLocal() as db:
        g = db.scalar(select(Grievance).where(Grievance.ref_no == ref))
        purposes = [
            c.purpose
            for c in db.scalars(select(OutboundCall).where(OutboundCall.grievance_id == g.id))
        ]
    assert purposes == ["WORK_DONE"]
