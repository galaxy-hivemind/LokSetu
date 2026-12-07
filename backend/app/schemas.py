"""Pydantic request/response models for the mock CMS API."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import Actor, Priority, Status

Channel = Literal["EMAIL", "WHATSAPP", "SMS", "IN_APP"]
Language = Literal["en", "hi", "mr"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ActorContext(BaseModel):
    """Who is performing an action. AI_SYSTEM requires model, confidence and reasoning."""

    actor: Actor
    actor_id: str | None = None
    model: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    reasoning: str | None = None
    policy_rule: str | None = None


# ---------------------------------------------------------------- reference data


class DepartmentOut(ORM):
    department_id: str
    department_name: str
    service_scope: str
    jurisdiction_type: str
    jurisdiction_talukas: list[str]
    contact_email_demo: str
    contact_channel: str
    mock_webhook_id: str
    is_real_contact: bool


class CategoryOut(ORM):
    category_id: str
    category: str
    subcategory: str
    responsible_department_id: str
    responsible_department: str
    default_assignee: str
    sla_days: int
    sensitive: bool
    identity_hiding: bool
    default_priority: str
    auto_resolution_allowed: bool
    policy_note: str


class HistoryCaseOut(ORM):
    grievance_id: str
    complaint_text: str
    category_id: str
    category: str
    subcategory: str
    department_id: str
    taluka: str
    locality: str
    submission_date: date
    resolution_date: date | None
    resolution_days: int | None
    status: str
    resolution_text: str
    citizen_feedback: str
    priority: str
    sla_days: int
    sensitive: bool
    resolution_actor: str


class HistorySearchIn(BaseModel):
    query: str = Field(min_length=3)
    k: int = Field(default=5, ge=1, le=20)
    category_id: str | None = None
    taluka: str | None = None


class HistoryMatchOut(BaseModel):
    similarity: float
    case: HistoryCaseOut


class HistorySearchOut(BaseModel):
    embedding_model: str
    matches: list[HistoryMatchOut]
    note: str = "Retrieved cases are supporting evidence, not the decision."


# ---------------------------------------------------------------- grievances


class GrievanceCreate(BaseModel):
    """A citizen-confirmed draft. The Intake Agent (M2) produces this from chat or voice."""

    original_text: str = Field(min_length=5)
    transcript: str | None = None
    description: str | None = None
    language: Language = "en"
    category_id: str
    taluka: str
    locality: str = ""
    urgency: Priority = Priority.MEDIUM
    citizen_name: str | None = None
    citizen_contact: str | None = None
    channel: Literal["web", "phone"] = "web"
    citizen_confirmed_draft: bool = Field(
        description="The citizen confirmed the structured draft. Required before a ticket exists."
    )
    classification_confidence: float | None = Field(default=None, ge=0, le=1)
    ctx: ActorContext = ActorContext(actor=Actor.CITIZEN)


class GrievanceOut(ORM):
    id: int
    ref_no: str
    channel: str | None = None
    language: str
    original_text: str
    transcript: str | None
    description: str
    taluka: str
    locality: str
    urgency: str
    citizen_name: str | None
    citizen_contact: str | None
    category_id: str
    department_id: str
    assignee: str | None
    sensitive: bool
    identity_hiding: bool
    auto_resolution_allowed: bool
    priority: str
    priority_score: float | None
    priority_factors: dict | None
    classification_confidence: float | None
    classification_rationale: str | None = None
    classification_model: str | None = None
    evidence: list | None = None
    policy_decision: str | None
    policy_rule: str | None
    ai_summary: str | None
    sentiment: str | None
    breach_risk: float | None
    status: str
    escalated: bool
    citizen_confirmed: bool
    sla_due_at: datetime
    incident_id: int | None
    trace_id: str | None
    trace_url: str | None = None
    created_at: datetime
    updated_at: datetime


class AssignIn(BaseModel):
    department_id: str | None = Field(default=None, description="Defaults to the master mapping")
    assignee: str | None = Field(default=None, description="Defaults to the master assignee")
    ctx: ActorContext | None = Field(
        default=None,
        description="Only the AI agent account sets this; humans are recorded as themselves",
    )


class StatusIn(BaseModel):
    status: Status
    note: str | None = None
    ctx: ActorContext | None = None


class EscalateIn(BaseModel):
    reason: str = Field(min_length=3)
    level: Literal["SUPERVISOR", "DISTRICT"] = "SUPERVISOR"
    ctx: ActorContext | None = None


class CitizenFeedbackIn(BaseModel):
    code: str = Field(min_length=4, max_length=12, description="The citizen's access code")
    note: str | None = Field(default=None, max_length=1000)


class NotifyIn(BaseModel):
    channel: Channel = "WHATSAPP"
    message: str = Field(min_length=1, max_length=1000)
    ctx: ActorContext | None = None


# ---------------------------------------------------------------- other resources


class IncidentOut(ORM):
    id: int
    category_id: str
    taluka: str
    locality: str
    summary: str
    status: str
    created_at: datetime
    grievance_refs: list[str] = []


class AlertOut(ORM):
    id: int
    grievance_id: int | None
    incident_id: int | None
    kind: str
    level: str
    message: str
    raised_by: str
    acknowledged: bool
    created_at: datetime


class AuditOut(ORM):
    id: int
    grievance_id: int | None
    actor: str
    actor_id: str | None
    action: str
    model: str | None
    confidence: float | None
    reasoning: str | None
    policy_rule: str | None
    before: dict | None
    after: dict | None
    trace_id: str | None
    timestamp: datetime


class NotificationOut(ORM):
    id: int
    grievance_id: int
    channel: str
    language: str
    message: str
    created_at: datetime


class WebhookEventOut(ORM):
    id: int
    direction: str
    mock_webhook_id: str
    event: str
    grievance_id: int | None
    payload: dict
    forwarded_to: str | None
    delivery_status: str
    created_at: datetime


class IncidentMember(BaseModel):
    ref_no: str
    status: str
    taluka: str
    locality: str
    created_at: datetime


class WorkflowEvent(BaseModel):
    """A citizen-safe timeline entry: what happened and who did it, without AI internals."""

    at: datetime
    label: str
    by: Literal["AI assistant", "Officer", "You", "System"]


class TimelineOut(BaseModel):
    ref_no: str
    status: str
    department: str
    sla_due_at: datetime
    awaiting_citizen: bool
    human_review: bool
    events: list[WorkflowEvent]


class PhotoOut(ORM):
    id: int
    grievance_id: int
    kind: Literal["BEFORE", "AFTER"]
    uploaded_by: str
    content_type: str
    size: int
    width: int
    height: int
    caption: str | None
    created_at: datetime


class PhotoAssessmentOut(ORM):
    id: int
    before_photo_ids: list[int]
    after_photo_ids: list[int]
    model: str
    result: dict
    requested_by: str
    created_at: datetime
    note: str = "AI assessment of photos. Not verified. A person decides."


class CaseFile(BaseModel):
    """Everything an officer needs to review a case and the AI's reasoning."""

    grievance: GrievanceOut
    incident_members: list[IncidentMember]
    audit: list[AuditOut]
    notifications: list[NotificationOut]
    webhooks: list[WebhookEventOut]
    photos: list[PhotoOut] = []
    photo_assessments: list[PhotoAssessmentOut] = []


# ---------------------------------------------------------------- accounts


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)
    # Which portal is being signed in to. Each portal accepts only its own roles.
    portal: Literal["officer", "supervisor"] | None = None


class GoogleLoginIn(BaseModel):
    credential: str = Field(min_length=20, max_length=4000)  # the Google ID token (JWT)


class CitizenOut(ORM):
    id: int
    email: str
    name: str
    picture: str | None = None


class CitizenTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    citizen: CitizenOut


class UserOut(ORM):
    id: int
    username: str
    display_name: str
    role: str
    department_id: str | None
    scope: str
    can_view_identity: bool
    active: bool


class DemoAccount(BaseModel):
    username: str
    display_name: str
    role: str
    department_id: str | None = None
    department_name: str | None = None


class DemoAccounts(BaseModel):
    officers: list[DemoAccount] = []
    supervisors: list[DemoAccount] = []
    citizen_name: str


class DemoStaffIn(BaseModel):
    username: str = Field(max_length=64)
    portal: Literal["officer", "supervisor"]


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-z0-9._-]+$")
    display_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=10, max_length=200)
    role: Literal["officer", "supervisor", "admin", "agent"]
    department_id: str | None = None
    scope: Literal["department", "all"] = "department"
    can_view_identity: bool = False


class UserUpdate(BaseModel):
    active: bool | None = None
    password: str | None = Field(default=None, min_length=10, max_length=200)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=10, max_length=200)
