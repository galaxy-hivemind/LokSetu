"""Agent entry points used by the citizen chat portal."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import actions, speech
from app.agents.graph import run_intake, run_submit
from app.agents.schemas import ChatMessage, IntakeIn, IntakeOut, SubmitIn, SubmitOut, VoiceOut
from app.auth import citizen_account, public_rate_limit
from app.db import get_db
from app.models import CitizenAccount, Grievance

# The citizen assistant is for signed-in citizens (Google); the per-IP limit still applies.
router = APIRouter(
    prefix="/agent",
    tags=["agent"],
    dependencies=[Depends(public_rate_limit), Depends(citizen_account)],
)

MAX_AUDIO_BYTES = 10 * 1024 * 1024


@router.post(
    "/intake",
    response_model=IntakeOut,
    summary="Turn a text complaint into a draft; asks a follow-up if details are missing",
)
def intake(body: IntakeIn, db: Session = Depends(get_db)):
    return run_intake(db, body)


@router.post(
    "/voice",
    response_model=VoiceOut,
    summary="Transcribe a voice complaint (Marathi/Hindi/English), then run intake",
)
async def voice(
    audio: UploadFile = File(...),
    language: str | None = Form(default=None, pattern="^(en|hi|mr)$"),
    session_id: str | None = Form(default=None, max_length=200),
    db: Session = Depends(get_db),
):
    data = await audio.read()
    if not data or len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413 if data else 422, "Audio must be between 1 byte and 10 MB")
    try:
        transcript = speech.transcribe(
            data, audio.filename or "audio.webm", audio.content_type or "audio/webm", language
        )
    except speech.SpeechUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    if not transcript.text:
        raise HTTPException(422, "No speech was recognised; please try again")
    intake_out = run_intake(
        db,
        IntakeIn(
            messages=[ChatMessage(role="user", text=transcript.text)],
            language_hint=transcript.language or language,
            session_id=session_id,
            channel="voice",
        ),
    )
    return VoiceOut(
        transcript=transcript.text, detected_language=transcript.language, intake=intake_out
    )


@router.post(
    "/submit",
    response_model=SubmitOut,
    status_code=201,
    summary="After the citizen confirms the draft: classify, apply the policy gate, route, notify",
)
def submit(
    body: SubmitIn,
    db: Session = Depends(get_db),
    account: CitizenAccount = Depends(citizen_account),
):
    try:
        out = run_submit(db, body)
        g = db.get(Grievance, out.grievance.id)
        if g is not None:
            g.citizen_account_id = account.id
            db.commit()
        return out
    except actions.NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=speech.MAX_SPOKEN_CHARS)
    language: str = Field(default="en", pattern="^(en|hi|mr)$")


@router.post(
    "/speak",
    summary="Read a reply aloud in Marathi, Hindi or English (WAV audio)",
    response_class=Response,
    responses={200: {"content": {"audio/wav": {}}}},
)
def speak(body: SpeakIn):
    try:
        audio = speech.synthesize(body.text, body.language)
    except speech.SpeechUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
