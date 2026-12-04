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
