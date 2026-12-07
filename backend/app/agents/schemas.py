"""Models exchanged between the agent graphs, the LLM layer and the API."""

from typing import Literal

from pydantic import BaseModel, Field

from app.models import Priority
from app.schemas import GrievanceOut, Language


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=4000)


class Draft(BaseModel):
    """The structured complaint the citizen confirms before a ticket exists."""

    language: Language = "en"
    category_id: str | None = None
    description: str | None = None
    taluka: str | None = None
    locality: str = ""
    urgency: Priority = Priority.MEDIUM
    missing_details: list[str] = []
    summary: str | None = None
    sentiment: str | None = None


class Suggestion(BaseModel):
    category_id: str
    category: str
    subcategory: str
    confidence: float
    runner_up_category_id: str | None = None
    runner_up_confidence: float = 0.0
    rationale: str
    method: str  # gemini-... | knn-evidence
    # Does the category name this very problem? partial / none: the nearest one was used, so the
    # confidence is capped (a person checks it) and the citizen hears their own words back.
    fit: str = "exact"


class Evidence(BaseModel):
    """A retrieved past case. Supporting evidence only, never the decision."""

    grievance_id: str
    similarity: float
    category_id: str
    subcategory: str
    taluka: str
    complaint_text: str
    resolution_text: str
    resolution_days: int | None
    citizen_feedback: str


SESSION = Field(
    default=None,
    max_length=200,
    pattern=r"^[\x20-\x7e]+$",
    description="Chat conversation id. Traces of one conversation are grouped by it.",
)


class IntakeIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)
    session_id: str | None = SESSION
    channel: Literal["text", "voice"] = "text"
    draft: Draft | None = None
    language_hint: Language | None = None


class IntakeOut(BaseModel):
    reply: str
    draft: Draft
    ready_for_confirmation: bool
    suggestion: Suggestion | None
    evidence: list[Evidence]
    llm: str
    trace_id: str | None = None
    ai_generated: bool = True
    note: str = "AI-generated draft. Not verified. Please check it before confirming."


class SubmitIn(BaseModel):
    session_id: str | None = SESSION
    draft: Draft
    original_text: str = Field(min_length=5)
    transcript: str | None = None
    citizen_name: str | None = None
    citizen_contact: str | None = None
    citizen_confirmed: bool
    channel: Literal["web", "phone"] = "web"


class PolicyOut(BaseModel):
    decision: str
    rule_id: str
    reason: str
    sensitive_override: bool
    mask_pii: bool


class SubmitOut(BaseModel):
    grievance: GrievanceOut
    access_code: str
    policy: PolicyOut
    suggestion: Suggestion
    evidence: list[Evidence]
    notification: str
    llm: str
    trace_id: str | None = None


class VoiceOut(BaseModel):
    transcript: str
    detected_language: str | None
    intake: IntakeOut
