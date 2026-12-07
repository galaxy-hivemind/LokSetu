"""The phone line: a rural caller on any basic phone files, checks or confirms a complaint by voice.

Flow (each step is one webhook from the telephone provider)
  call -> language (keypad 1/2/3) -> menu (1 new complaint, 2 check status)
  new complaint: speak -> AI reads back what it understood -> 1 submit / 2 say again
                 -> reference number and a numeric secret code are spoken twice
  status:        six-digit complaint number + six-digit code -> status; if the department says it
                 is solved the caller presses 1 (solved) or 2 (not solved: reopens and escalates)

The complaint goes through the same intake agent, policy gate and routing as the website, so a
sensitive complaint is still held for a person. Nothing here lets the AI reject or close a case.
"""

import hashlib
import hmac
import logging
from datetime import timedelta

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import actions, auth, speech
from app import telephony as T
from app.agents.graph import run_intake, run_submit
from app.agents.schemas import ChatMessage, Draft, IntakeIn, SubmitIn
from app.config import get_settings
from app.db import get_db
from app.models import (
    CallSession,
    Department,
    Grievance,
    OutboundCall,
    Status,
    as_utc,
    utcnow,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/telephony", tags=["phone line"])

_FALLBACK = "Sorry, the LokSetu phone line is not available right now. Please try again later."


def _caller_hash(number: str) -> str:
    return hmac.new(auth.jwt_secret().encode(), number.encode(), hashlib.sha256).hexdigest()


def _lg(sess: CallSession) -> str:
    return sess.language if sess.language in ("en", "hi", "mr") else "en"


def _load(db: Session, params: dict[str, str]) -> CallSession | None:
    return db.scalar(select(CallSession).where(CallSession.call_sid == params.get("CallSid", "")))


def _end(sess: CallSession, text: str, db: Session, *, thanks: bool = True) -> Response:
    lg = _lg(sess)
    sess.state = "DONE"
    db.commit()
    return T.twiml(T.say(text, lg), T.say(T.P["thanks"][lg], lg) if thanks else "", hangup=True)


# ---------------------------------------------------------------- prompts for each state


def _lang_prompt() -> Response:
    inner = "".join(T.say(text, lang) for lang, text in T.LANG_MENU)
    return T.twiml(T.gather("/telephony/language", inner, 1), T.redirect("/telephony/again"))


def _render(sess: CallSession, prefix: str = "") -> Response:
    lg = _lg(sess)
    say = lambda key: T.say(T.P[key][lg], lg)  # noqa: E731
    pre = T.say(prefix, lg) if prefix else ""
    again = T.redirect("/telephony/again")
    match sess.state:
        case "LANG":
            return _lang_prompt()
        case "MENU":
            return T.twiml(pre, T.gather("/telephony/menu", say("menu"), 1), again)
        case "SPEAK":
            return T.twiml(pre, say("speak"), T.record("/telephony/recorded"))
        case "CONFIRM":
            reply = (sess.messages or [{}])[-1].get("text", "")
            keys = T.say(reply + " " + T.P["confirm_keys"][lg], lg)
            return T.twiml(T.gather("/telephony/confirm", pre + keys, 1), again)
        case "STATUS_REF":
            return T.twiml(pre, T.gather("/telephony/status-ref", say("ask_ref"), 6, 12), again)
        case "STATUS_CODE":
            return T.twiml(pre, T.gather("/telephony/status-code", say("ask_code"), 6, 12), again)
        case "FEEDBACK":
            return T.twiml(T.gather("/telephony/feedback", pre + say("feedback_keys"), 1), again)
    return T.twiml(say("thanks"), hangup=True)


def _reprompt(db: Session, sess: CallSession, reason_key: str = "no_input") -> Response:
    """Nothing usable was pressed: say so and ask again, up to three times."""
    sess.tries += 1
    db.commit()
    lg = _lg(sess)
    if sess.tries >= 3:
        return _end(sess, T.P["too_many"][lg], db, thanks=False)
    return _render(sess, T.P[reason_key][lg])


# ---------------------------------------------------------------- webhooks


async def _handle(request: Request, fn, db: Session) -> Response:
    params = await T.verified_form(request)
    return await run_in_threadpool(fn, db, params)


@router.post("/voice", summary="Provider webhook: an incoming call")
async def incoming(request: Request, db: Session = Depends(get_db)):
    return await _handle(request, _incoming, db)


def _incoming(db: Session, p: dict[str, str]) -> Response:
    if not get_settings().sarvam_api_key:
        return T.twiml_text_only(_FALLBACK)
    sid, number = p.get("CallSid", ""), p.get("From", "")
    if not sid:
        raise HTTPException(422, "CallSid is missing")
    who = _caller_hash(number)
    recent = db.scalar(
        select(func.count())
        .select_from(CallSession)
        .where(
            CallSession.caller_hash == who, CallSession.created_at > utcnow() - timedelta(hours=1)
        )
    )
    if (recent or 0) >= get_settings().phone_calls_per_hour:
        return T.twiml(*(T.say(T.P["busy"][lg], lg) for lg in ("mr", "hi", "en")), hangup=True)
    if _load(db, p) is None:
        db.add(CallSession(call_sid=sid, caller_hash=who, messages=[], transcripts=[]))
        db.commit()
    return _lang_prompt()


@router.post("/again", summary="Provider webhook: no key was pressed, repeat the question")
async def again(request: Request, db: Session = Depends(get_db)):
    return await _handle(request, _again, db)


def _again(db: Session, p: dict[str, str]) -> Response:
    sess = _load(db, p)
    if sess is None:
        return _lang_prompt()
    if sess.state == "LANG":
        sess.tries += 1
        db.commit()
        if sess.tries >= 3:
            return T.twiml(T.say(T.P["too_many"]["en"], "en"), hangup=True)
        return _lang_prompt()
    return _reprompt(db, sess)


@router.post("/language", summary="Provider webhook: language chosen on the keypad")
async def language(request: Request, db: Session = Depends(get_db)):
    return await _handle(request, _language, db)


def _language(db: Session, p: dict[str, str]) -> Response:
    sess = _load(db, p)
    if sess is None:
        return _lang_prompt()
    lang = T.DIGIT_LANG.get(p.get("Digits", ""))
    if lang is None:
        return _lang_prompt()
    sess.language, sess.state, sess.tries = lang, "MENU", 0
    db.commit()
    return _render(sess)


@router.post("/menu", summary="Provider webhook: new complaint or check a complaint")
async def menu(request: Request, db: Session = Depends(get_db)):
    return await _handle(request, _menu, db)


def _menu(db: Session, p: dict[str, str]) -> Response:
    sess = _load(db, p)
    if sess is None:
        return _lang_prompt()
    choice = {"1": "SPEAK", "2": "STATUS_REF"}.get(p.get("Digits", ""))
    if choice is None:
        return _reprompt(db, sess)
    sess.state, sess.tries = choice, 0
    db.commit()
    return _render(sess)


# ---- filing a complaint


@router.post("/recorded", summary="Provider webhook: the caller finished describing the problem")
async def recorded(request: Request, db: Session = Depends(get_db)):
    return await _handle(request, _recorded, db)


def _fetch_recording(url: str) -> bytes:
    s = get_settings()
    if not T.recording_host_ok(url):
        raise speech.SpeechUnavailable("Recording was not on the provider's server")
    try:
        res = httpx.get(
            url + ".wav",
            auth=(s.twilio_account_sid or "", s.twilio_auth_token or ""),
            timeout=20,
            follow_redirects=False,
        )
    except httpx.HTTPError as exc:
        raise speech.SpeechUnavailable(f"Could not fetch the recording: {exc}") from exc
    if res.status_code != 200 or not res.content:
        raise speech.SpeechUnavailable(f"Recording fetch returned {res.status_code}")
    return res.content


def _delete_recording(url: str) -> None:
    """The caller voice is not kept: delete the recording at the provider once transcribed."""
    s = get_settings()
    try:
        if T.recording_host_ok(url):
            httpx.delete(
                url, auth=(s.twilio_account_sid or "", s.twilio_auth_token or ""), timeout=10
            )
    except httpx.HTTPError:
        log.warning("Could not delete a recording at the provider")


def _recording_audio(url: str) -> tuple[bytes, str, str]:
    """The caller's audio: from the browser simulator, or fetched from the telephone provider."""
    sim = T.SIM_AUDIO.get()
    if sim is not None:
        return sim
    return _fetch_recording(url), "call.wav", "audio/wav"


def _recorded(db: Session, p: dict[str, str]) -> Response:
    sess = _load(db, p)
    if sess is None:
        return _lang_prompt()
    lg = _lg(sess)
    sess.turns += 1
    if sess.turns > get_settings().phone_max_turns:
        return _end(sess, T.P["too_many"][lg], db, thanks=False)
    url = p.get("RecordingUrl", "")
    try:
        seconds = int(p.get("RecordingDuration", "0") or 0)
    except ValueError:
        seconds = 0
    if not url or seconds < 1:
        db.commit()
        return _render(sess, T.P["no_speech"][lg])
    try:
        audio, filename, mime = _recording_audio(url)
        text = speech.transcribe(audio, filename, mime, lg).text
        _delete_recording(url)
        if not text:
            db.commit()
            return _render(sess, T.P["no_speech"][lg])
        messages = [*(sess.messages or []), {"role": "user", "text": text}]
        out = run_intake(
            db,
            IntakeIn(
                messages=[ChatMessage(**m) for m in messages],
                session_id=f"call-{sess.id}",
                channel="voice",
                draft=Draft(**sess.draft) if sess.draft else None,
                language_hint=lg,
            ),
        )
    except Exception:  # speech, model or database trouble: never leave the caller in silence
        log.exception("Phone intake failed")
        db.rollback()
        return _end(sess, T.P["problem"][lg], db, thanks=False)
    sess.messages = [*messages, {"role": "assistant", "text": out.reply}]
    sess.transcripts = [*(sess.transcripts or []), text]
    sess.draft = out.draft.model_dump(mode="json")
    sess.tries = 0
    if out.ready_for_confirmation and out.draft.taluka:
        sess.state = "CONFIRM"
        db.commit()
        return _render(sess)
    sess.state = "SPEAK"
    db.commit()
    # Ask the follow-up question, then listen again.
    return T.twiml(T.say(out.reply, lg), T.record("/telephony/recorded"))


@router.post(
    "/confirm", summary="Provider webhook: submit the understood complaint, or say it again"
)
async def confirm(request: Request, db: Session = Depends(get_db)):
    return await _handle(request, _confirm, db)


def _confirm(db: Session, p: dict[str, str]) -> Response:
    sess = _load(db, p)
    if sess is None or sess.state != "CONFIRM" or not sess.draft:
        return _lang_prompt()
    lg = _lg(sess)
    digit = p.get("Digits", "")
    if digit == "2":
        sess.state, sess.messages, sess.transcripts, sess.draft, sess.tries = (
            "SPEAK",
            [],
            [],
            None,
            0,
        )
        db.commit()
        return T.twiml(T.say(T.P["again_speak"][lg], lg), T.record("/telephony/recorded"))
    if digit != "1":
        return _reprompt(db, sess)
    heard = [m["text"] for m in sess.messages or [] if m["role"] == "user"]
    try:
        out = run_submit(
            db,
            SubmitIn(
                draft=Draft(**sess.draft),
                original_text="\n".join(heard),
                transcript="\n".join(sess.transcripts or []) or None,
                # The simulator's caller id is only a pseudonym for rate limiting, never a contact.
                citizen_contact=None if p.get("From", "").startswith("sim-") else p.get("From"),
                citizen_confirmed=True,
                session_id=f"call-{sess.id}",
                channel="phone",
            ),
        )
    except (actions.NotFound, ValueError, Exception):  # noqa: B014 (report any failure by voice)
        log.exception("Phone submit failed")
        db.rollback()
        return _end(sess, T.P["problem"][lg], db, thanks=False)
    g = out.grievance
    dept = db.get(Department, g.department_id)
    extra = T.P["human_extra"][lg] if out.policy.decision == "HUMAN_REVIEW" else ""
    ref = T.digits_spoken(g.ref_no.rsplit("-", 1)[-1])
    code = T.digits_spoken(out.access_code)
    sess.grievance_ref = g.ref_no
    return _end(
        sess,
        T.P["registered"][lg].format(
            dept=dept.department_name if dept else "", extra=extra, ref=ref, code=code
        ),
        db,
    )


# ---- checking a complaint


@router.post("/status-ref", summary="Provider webhook: complaint number entered")
async def status_ref(request: Request, db: Session = Depends(get_db)):
    return await _handle(request, _status_ref, db)


def _status_ref(db: Session, p: dict[str, str]) -> Response:
    sess = _load(db, p)
    if sess is None:
        return _lang_prompt()
    digits = p.get("Digits", "")
    if len(digits) != 6 or not digits.isdigit():
        return _reprompt(db, sess)
    sess.ref_digits, sess.state, sess.tries = digits, "STATUS_CODE", 0
    db.commit()
    return _render(sess)


@router.post("/status-code", summary="Provider webhook: secret code entered")
async def status_code(request: Request, db: Session = Depends(get_db)):
    return await _handle(request, _status_code, db)


def _find(db: Session, ref_digits: str, code: str) -> Grievance | None:
    rows = db.scalars(
        select(Grievance)
        .where(Grievance.ref_no.like(f"LS-%-{ref_digits}"))
        .order_by(Grievance.id.desc())
    ).all()
    return next((g for g in rows if auth.codes_match(code, g.access_code)), None)


def _status_code(db: Session, p: dict[str, str]) -> Response:
    sess = _load(db, p)
    if sess is None or not sess.ref_digits:
        return _lang_prompt()
    lg = _lg(sess)
    code = p.get("Digits", "")
    key = f"phone:{sess.caller_hash}"
    auth.check_login_allowed(key)
    g = _find(db, sess.ref_digits, code) if len(code) == 6 and code.isdigit() else None
    if g is None:
        auth.record_login_failure(key)
        sess.failures += 1
        if sess.failures >= 3:
            return _end(sess, T.P["not_found"][lg], db)
        sess.state, sess.ref_digits = "STATUS_REF", None
        db.commit()
        return _render(sess, T.P["not_found"][lg])
    auth.clear_login_failures(key)
    dept = db.get(Department, g.department_id)
    word = T.STATE_WORDS[T.STATUS_KEY.get(str(g.status), "other")][lg].format(
        dept=dept.department_name if dept else ""
    )
    final = g.status in (Status.CLOSED, Status.REOPENED)
    answer = (T.P["status_closed"] if final else T.P["status"])[lg].format(
        state=word, date=as_utc(g.sla_due_at).strftime("%d %B %Y")
    )
    if g.status == Status.RESOLVED_PENDING_CONFIRMATION:
        sess.state, sess.grievance_ref, sess.tries = "FEEDBACK", g.ref_no, 0
        db.commit()
        return _render(sess, answer)
    return _end(sess, answer, db)


@router.post("/feedback", summary="Provider webhook: caller says solved or not solved")
async def feedback(request: Request, db: Session = Depends(get_db)):
    return await _handle(request, _feedback, db)


def _feedback(db: Session, p: dict[str, str]) -> Response:
    sess = _load(db, p)
    if sess is None or sess.state != "FEEDBACK" or not sess.grievance_ref:
        return _lang_prompt()
    lg = _lg(sess)
    digit = p.get("Digits", "")
    if digit not in ("1", "2"):
        return _reprompt(db, sess)
    g = db.scalar(select(Grievance).where(Grievance.ref_no == sess.grievance_ref))
    if g is None:
        return _end(sess, T.P["problem"][lg], db, thanks=False)
    try:
        if digit == "1":
            already_closed = g.status == Status.CLOSED
            actions.citizen_confirm(db, g, "Confirmed by phone", None)
            msg = T.P["closed_thanks" if already_closed else "confirmed"][lg]
        else:
            actions.citizen_dispute(db, g, "Disputed by phone", None)
            msg = T.P["disputed"][lg]
    except ValueError:
        db.rollback()
        msg = T.P["problem"][lg]
    return _end(sess, msg, db)


# ---- LokSetu calls the citizen back (see app/callbacks.py)


@router.post("/callback", summary="Provider webhook: the citizen answered LokSetu's call-back")
async def callback(request: Request, oc: int = Query(), db: Session = Depends(get_db)):
    params = await T.verified_form(request)
    return await run_in_threadpool(_callback, db, params, oc)


def _callback(db: Session, p: dict[str, str], call_id: int) -> Response:
    """Tell the citizen the work is finished and ask: 1 solved, 2 not solved."""
    oc = db.get(OutboundCall, call_id)
    g = db.get(Grievance, oc.grievance_id) if oc else None
    sid = p.get("CallSid", "")
    from app.callbacks import PURPOSES

    if (
        not sid
        or g is None
        or oc.status not in ("PENDING", "PLACED")
        or str(g.status) != PURPOSES.get(oc.purpose)
    ):
        return T.twiml(hangup=True)
    lg = g.language if g.language in ("en", "hi", "mr") else "en"
    oc.status, oc.answered_at = "ANSWERED", utcnow()
    sess = _load(db, p)
    if sess is None:
        sess = CallSession(call_sid=sid, caller_hash=oc.caller_hash, messages=[], transcripts=[])
        db.add(sess)
    sess.language, sess.state, sess.grievance_ref, sess.tries = lg, "FEEDBACK", g.ref_no, 0
    db.commit()
    dept = db.get(Department, g.department_id)
    ref = T.digits_spoken(g.ref_no.rsplit("-", 1)[-1])
    key = "case_closed" if oc.purpose == "CLOSED" else "work_done"
    return _render(sess, T.P[key][lg].format(ref=ref, dept=dept.department_name if dept else ""))


# ---------------------------------------------------------------- speech for the provider to play


@router.get("/tts", summary="Spoken prompt audio (signed, short-lived)", include_in_schema=False)
def tts(
    t: str = Query(max_length=1200),
    l: str = Query(pattern="^(en|hi|mr)$"),  # noqa: E741
    e: int = Query(),
    s: str = Query(max_length=64),
):
    if not T.speech_url_valid(t, l, e, s):
        raise HTTPException(403, "This link is not valid or has expired")
    try:
        audio = speech.synthesize(t, l)
    except speech.SpeechUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    return Response(
        audio, media_type="audio/wav", headers={"Cache-Control": "private, max-age=600"}
    )
