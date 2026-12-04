"""The phone line, driven the way the telephone provider drives it: signed webhooks."""

import re
import time
from urllib.parse import parse_qs, unquote, urlparse

import pytest
from sqlalchemy import select

from app import speech
from app import telephony as T
from app.api import telephony as phone
from app.config import get_settings
from app.db import SessionLocal
from app.models import Grievance, Status

BASE = "https://api.test.example"
TOKEN = "twilio-test-token"
ROAD = "There is a big pothole on the main road in Ardhapur, vehicles are getting damaged"


@pytest.fixture(autouse=True)
def line(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "twilio_auth_token", TOKEN)
    monkeypatch.setattr(s, "twilio_account_sid", "ACtest")
    monkeypatch.setattr(s, "public_api_url", BASE)
    monkeypatch.setattr(s, "sarvam_api_key", "test-key")
    monkeypatch.setattr(s, "phone_calls_per_hour", 50)
    monkeypatch.setattr(phone, "_fetch_recording", lambda url: b"RIFFfake")
    monkeypatch.setattr(phone, "_delete_recording", lambda url: None)


class Call:
    """One simulated call: posts correctly signed form data, like Twilio does."""

    def __init__(self, client, number="+919876543210"):
        self.c, self.number = client, number
        self.sid = f"CA{time.time_ns()}"

    def post(self, path, **fields):
        params = {"CallSid": self.sid, "From": self.number, **fields}
        sig = T.twilio_signature(TOKEN, BASE + path, params)
        return self.c.post(path, data=params, headers={"X-Twilio-Signature": sig})

    def press(self, path, digits):
        return self.post(path, Digits=digits)

    def record(self, text, monkeypatch, seconds="8"):
        monkeypatch.setattr(
            speech, "transcribe", lambda *a, **k: speech.Transcript(text=text, language=None)
        )
        return self.post(
            "/telephony/recorded",
            RecordingUrl="https://api.twilio.com/2010-04-01/Accounts/ACtest/Recordings/RE1",
            RecordingDuration=seconds,
        )


def spoken(res) -> str:
    """The sentences the response asks the provider to play."""
    out = []
    for m in re.findall(r"<Play>(.*?)</Play>", res.text):
        q = parse_qs(urlparse(m.replace("&amp;", "&")).query)
        out.append(unquote(q["t"][0]))
    return " ".join(out)


def start(anon, number, lang="3", menu="1"):
    call = Call(anon, number)
    call.post("/telephony/voice")
    call.press("/telephony/language", lang)
    call.press("/telephony/menu", menu)
    return call


def file_by_phone(anon, monkeypatch, number, text, followup):
    call = start(anon, number)
    r = call.record(text, monkeypatch)
    if "/telephony/confirm" not in r.text:  # the agent asked a follow-up: answer it
        r = call.record(followup, monkeypatch)
    assert "/telephony/confirm" in r.text
    return call.press("/telephony/confirm", "1")


def last_phone_case():
    with SessionLocal() as db:
        return db.scalars(
            select(Grievance).where(Grievance.channel == "phone").order_by(Grievance.id.desc())
        ).first()


def test_webhooks_refuse_unsigned_and_forged_calls(anon):
    form = {"CallSid": "CA1", "From": "+919876543210"}
    assert anon.post("/telephony/voice", data=form).status_code == 403
    bad = {"X-Twilio-Signature": "not-a-signature"}
    assert anon.post("/telephony/voice", data=form, headers=bad).status_code == 403
    # A signature made for different fields does not carry over.
    other = {**form, "From": "+911111111111"}
    sig = T.twilio_signature(TOKEN, BASE + "/telephony/voice", other)
    headers = {"X-Twilio-Signature": sig}
    assert anon.post("/telephony/voice", data=form, headers=headers).status_code == 403


def test_line_is_off_without_credentials(anon, monkeypatch):
    monkeypatch.setattr(get_settings(), "twilio_auth_token", None)
    assert anon.post("/telephony/voice", data={"CallSid": "x"}).status_code == 503


def test_speech_urls_are_signed_and_expire(anon, monkeypatch):
    monkeypatch.setattr(speech, "synthesize", lambda text, lang: b"RIFFaudio")
    path = T.speech_url("Hello", "en").replace(BASE, "")
    assert anon.get(path).status_code == 200
    assert anon.get(path.replace("Hello", "Bye")).status_code == 403
    assert anon.get(path.replace("l=en", "l=hi")).status_code == 403
    expiry = re.search(r"e=(\d+)", path).group(1)
    assert anon.get(path.replace(expiry, str(int(time.time()) - 5))).status_code == 403


def test_recordings_only_come_from_the_provider():
    assert T.recording_host_ok("https://api.twilio.com/2010-04-01/x")
    assert not T.recording_host_ok("https://evil.example/x")
    assert not T.recording_host_ok("http://api.twilio.com/x")
    assert not T.recording_host_ok("https://api.twilio.com.evil.example/x")


def test_chunks_keep_prompts_short():
    parts = T.chunks("Namaskar. " * 80)
    assert all(len(p) <= T.CHUNK_CHARS for p in parts) and len(parts) > 1


def test_full_call_files_a_complaint_by_voice(anon, monkeypatch):
    r = file_by_phone(anon, monkeypatch, "+919876543210", ROAD, "The taluka is Ardhapur")
    assert "<Hangup/>" in r.text
    said = spoken(r)
    assert "Your complaint number is" in said and "Your secret code is" in said
    g = last_phone_case()
    assert g is not None and g.citizen_contact == "+919876543210"
    assert g.access_code.isdigit() and len(g.access_code) == 6  # keypad friendly
    assert g.citizen_account_id is None
    assert ", ".join(g.ref_no.rsplit("-", 1)[-1]) in said  # the number spoken is this complaint's


def test_silence_asks_again_then_hangs_up(anon):
    call = start(anon, "+919444444444", lang="1")
    assert "<Record" in call.post("/telephony/recorded", RecordingDuration="0").text
    c2 = Call(anon, "+919555555555")
    c2.post("/telephony/voice")
    c2.press("/telephony/language", "2")
    last = None
    for _ in range(3):
        last = c2.post("/telephony/again")
    assert "<Hangup/>" in last.text


def test_recording_trouble_is_spoken_not_silent(anon, monkeypatch):
    call = start(anon, "+919666666666")

    def boom(*a, **k):
        raise speech.SpeechUnavailable("down")

    monkeypatch.setattr(speech, "transcribe", boom)
    url = "https://api.twilio.com/r/1"
    r = call.post("/telephony/recorded", RecordingUrl=url, RecordingDuration="5")
    assert "<Hangup/>" in r.text and "went wrong" in spoken(r)


def test_sensitive_complaint_is_still_held_for_a_person(anon, monkeypatch):
    text = "Some men harass women near the bus stand in Loha every evening"
    r = file_by_phone(anon, monkeypatch, "+919000000001", text, "It is in Loha taluka")
    assert "officer will look at it personally" in spoken(r)
    g = last_phone_case()
    assert g.sensitive and g.status == Status.HUMAN_REVIEW


def test_status_check_needs_both_number_and_code(anon, monkeypatch):
    file_by_phone(anon, monkeypatch, "+919777777777", ROAD, "The taluka is Ardhapur")
    g = last_phone_case()
    ref, code = g.ref_no.rsplit("-", 1)[-1], g.access_code
    call = start(anon, "+919111111111", menu="2")
    assert "<Gather" in call.press("/telephony/status-ref", ref).text
    wrong = call.press("/telephony/status-code", "999999")
    assert "could not find" in spoken(wrong) and "/telephony/status-ref" in wrong.text
    call.press("/telephony/status-ref", ref)
    ok = call.press("/telephony/status-code", code)
    assert "Your complaint is" in spoken(ok) and "<Hangup/>" in ok.text


def test_status_lookups_are_limited_per_call(anon):
    call = start(anon, "+919222222222", menu="2")
    last = None
    for _ in range(3):
        call.press("/telephony/status-ref", "000001")
        last = call.press("/telephony/status-code", "123456")
    assert "<Hangup/>" in last.text


@pytest.mark.parametrize(("digit", "expected"), [("1", Status.CLOSED), ("2", Status.REOPENED)])
def test_caller_can_confirm_or_dispute_by_phone(anon, client, digit, expected):
    from tests.test_auth import POTHOLE, file_as_citizen

    ref = file_as_citizen(anon, POTHOLE)["grievance"]["ref_no"]
    client.post(f"/grievances/{ref}/status", json={"status": "IN_PROGRESS"})
    client.post(f"/grievances/{ref}/status", json={"status": "RESOLVED_PENDING_CONFIRMATION"})
    with SessionLocal() as db:  # phone callers hold numeric codes: give this case one
        g = db.scalar(select(Grievance).where(Grievance.ref_no == ref))
        g.access_code = "246810"
        db.commit()
    call = start(anon, f"+9199{digit}0000000", menu="2")
    call.press("/telephony/status-ref", ref.rsplit("-", 1)[-1])
    r = call.press("/telephony/status-code", "246810")
    assert "/telephony/feedback" in r.text
    assert "<Hangup/>" in call.press("/telephony/feedback", digit).text
    with SessionLocal() as db:
        assert db.scalar(select(Grievance.status).where(Grievance.ref_no == ref)) == expected


def test_calls_per_caller_are_limited(anon, monkeypatch):
    monkeypatch.setattr(get_settings(), "phone_calls_per_hour", 2)
    number = "+919333333333"
    for _ in range(2):
        assert "<Gather" in Call(anon, number).post("/telephony/voice").text
    third = Call(anon, number).post("/telephony/voice")
    assert "<Hangup/>" in third.text and "<Gather" not in third.text


def test_no_speech_key_falls_back_to_a_plain_message(anon, monkeypatch):
    monkeypatch.setattr(get_settings(), "sarvam_api_key", None)
    r = Call(anon).post("/telephony/voice")
    assert "<Say" in r.text and "<Hangup/>" in r.text
