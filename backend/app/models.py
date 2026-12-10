"""SQLAlchemy models for the mock grievance CMS."""

from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import get_settings
from app.db import Base, Embedding


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_utc(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; they are always stored as UTC."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


class Role(StrEnum):
    OFFICER = "officer"
    SUPERVISOR = "supervisor"
    ADMIN = "admin"
    AGENT = "agent"  # service account for the AI agent calling the API


class Actor(StrEnum):
    AI_SYSTEM = "AI_SYSTEM"
    HUMAN_OFFICER = "HUMAN_OFFICER"
    CITIZEN = "CITIZEN"
    SYSTEM_SCHEDULER = "SYSTEM_SCHEDULER"


class Status(StrEnum):
    SUBMITTED = "SUBMITTED"
    ROUTED = "ROUTED"
    HUMAN_REVIEW = "HUMAN_REVIEW"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED_PENDING_CONFIRMATION = "RESOLVED_PENDING_CONFIRMATION"
    CLOSED = "CLOSED"
    REOPENED = "REOPENED"
    REJECTED = "REJECTED"


class Priority(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


# ---------------------------------------------------------------- people


class User(Base):
    """A staff account. Citizens file complaints without an account (they get an access code)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(16))
    # Officers see only their own department's cases unless scope == "all".
    department_id: Mapped[str | None] = mapped_column(
        ForeignKey("departments.department_id"), nullable=True
    )
    scope: Mapped[str] = mapped_column(String(16), default="department")
    # May see the identity of citizens in identity-hiding categories (for their department).
    can_view_identity: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CitizenAccount(Base):
    """A citizen who signed in with Google. Staff accounts live in `users`; the two never mix."""

    __tablename__ = "citizen_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    google_sub: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(254))
    name: Mapped[str] = mapped_column(String(200), default="")
    picture: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CallSession(Base):
    """One phone call to the helpline: where the caller is in the conversation.

    Kept in the database, not memory, because each Twilio webhook may reach a different server.
    The caller's number is never stored here, only a keyed hash (for the per-caller call limit).
    """

    __tablename__ = "call_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    call_sid: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    caller_hash: Mapped[str] = mapped_column(String(64), index=True)
    language: Mapped[str] = mapped_column(String(8), default="en")
    state: Mapped[str] = mapped_column(String(24), default="LANG")
    tries: Mapped[int] = mapped_column(Integer, default=0)  # unanswered prompts in this step
    turns: Mapped[int] = mapped_column(Integer, default=0)  # recordings processed
    failures: Mapped[int] = mapped_column(Integer, default=0)  # wrong status lookups
    messages: Mapped[list | None] = mapped_column(JSON, nullable=True)
    transcripts: Mapped[list | None] = mapped_column(JSON, nullable=True)
    draft: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ref_digits: Mapped[str | None] = mapped_column(String(12), nullable=True)
    grievance_ref: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OutboundCall(Base):
    """A call LokSetu makes to a citizen who filed by phone, e.g. "the work is finished".

    `caller_hash` is the keyed hash of the number they called from (the browser phone rings when
    it matches). The number itself is read from the complaint only when a real call is placed.
    """

    __tablename__ = "outbound_calls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[int] = mapped_column(ForeignKey("grievances.id"), index=True)
    caller_hash: Mapped[str] = mapped_column(String(64), index=True)
    purpose: Mapped[str] = mapped_column(String(24), default="WORK_DONE")
    # PENDING (waiting to ring) | PLACED (handed to the provider) | ANSWERED | DECLINED | FAILED
    status: Mapped[str] = mapped_column(String(16), default="PENDING", index=True)
    provider_sid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------- reference data


class Department(Base):
    __tablename__ = "departments"

    department_id: Mapped[str] = mapped_column(String(8), primary_key=True)
    department_name: Mapped[str] = mapped_column(String(200))
    service_scope: Mapped[str] = mapped_column(Text, default="")
    jurisdiction_type: Mapped[str] = mapped_column(String(64), default="")
    jurisdiction_talukas: Mapped[list[str]] = mapped_column(JSON, default=list)
    contact_email_demo: Mapped[str] = mapped_column(String(200), default="")
    contact_channel: Mapped[str] = mapped_column(String(200), default="")
    mock_webhook_id: Mapped[str] = mapped_column(String(64), default="")
    is_real_contact: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")


class Category(Base):
    """One row of the Grievance Category Master: the source of truth for policy."""

    __tablename__ = "categories"

    category_id: Mapped[str] = mapped_column(String(8), primary_key=True)
    category: Mapped[str] = mapped_column(String(200))
    subcategory: Mapped[str] = mapped_column(String(200))
    responsible_department_id: Mapped[str] = mapped_column(ForeignKey("departments.department_id"))
    responsible_department: Mapped[str] = mapped_column(String(200))
    default_assignee: Mapped[str] = mapped_column(String(200))
    sla_days: Mapped[int] = mapped_column(Integer)
    sensitive: Mapped[bool] = mapped_column(Boolean)
    identity_hiding: Mapped[bool] = mapped_column(Boolean)
    default_priority: Mapped[str] = mapped_column(String(16))
    auto_resolution_allowed: Mapped[bool] = mapped_column(Boolean)
    policy_note: Mapped[str] = mapped_column(Text, default="")


class HistoryCase(Base):
    """A past grievance from the mock history: the RAG corpus and SLA statistics source."""

    __tablename__ = "history_cases"

    grievance_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    complaint_text: Mapped[str] = mapped_column(Text)
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.category_id"), index=True)
    category: Mapped[str] = mapped_column(String(200))
    subcategory: Mapped[str] = mapped_column(String(200))
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.department_id"))
    taluka: Mapped[str] = mapped_column(String(64), index=True)
    locality: Mapped[str] = mapped_column(String(128))
    submission_date: Mapped[date] = mapped_column(Date)
    resolution_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32))
    resolution_text: Mapped[str] = mapped_column(Text, default="")
    citizen_feedback: Mapped[str] = mapped_column(String(64), default="")
    priority: Mapped[str] = mapped_column(String(16))
    sla_days: Mapped[int] = mapped_column(Integer)
    sensitive: Mapped[bool] = mapped_column(Boolean)
    identity_hiding: Mapped[bool] = mapped_column(Boolean)
    resolution_actor: Mapped[str] = mapped_column(String(32))
    ai_auto_closed: Mapped[bool] = mapped_column(Boolean)
    data_origin: Mapped[str] = mapped_column(String(32), default="SYNTHETIC_DEMO")

    embedding: Mapped[list[float] | None] = mapped_column(
        Embedding(get_settings().embedding_dim), nullable=True, deferred=True
    )
    embedding_model: Mapped[str | None] = mapped_column(String(64), nullable=True)

    @property
    def resolution_days(self) -> int | None:
        if self.resolution_date is None:
            return None
        return (self.resolution_date - self.submission_date).days


# ---------------------------------------------------------------- live grievances


class Incident(Base):
    """A group of related grievances. Members keep their own ref numbers and updates."""

    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.category_id"))
    taluka: Mapped[str] = mapped_column(String(64))
    locality: Mapped[str] = mapped_column(String(128), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="OPEN")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    grievances: Mapped[list["Grievance"]] = relationship(back_populates="incident")


class Grievance(Base):
    __tablename__ = "grievances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ref_no: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    # Secret known to the citizen. Reference numbers are sequential, so tracking, confirming
    # or disputing a complaint needs this code as well.
    access_code: Mapped[str | None] = mapped_column(String(12), nullable=True)

    # Citizen-provided content
    # Set when the complaint was filed by a signed-in citizen (their "My complaints" list).
    citizen_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("citizen_accounts.id"), nullable=True, index=True
    )
    # How it arrived: "web" (portal chat) or "phone" (the helpline). Null on older rows.
    channel: Mapped[str | None] = mapped_column(String(16), nullable=True)
    citizen_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    citizen_contact: Mapped[str | None] = mapped_column(String(200), nullable=True)
    language: Mapped[str] = mapped_column(String(8), default="en")
    original_text: Mapped[str] = mapped_column(Text)
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    taluka: Mapped[str] = mapped_column(String(64))
    locality: Mapped[str] = mapped_column(String(128), default="")
    urgency: Mapped[str] = mapped_column(String(16), default=Priority.MEDIUM)

    # Classification and routing (policy fields are copied from the Category Master)
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.category_id"), index=True)
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.department_id"))
    assignee: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    identity_hiding: Mapped[bool] = mapped_column(Boolean, default=False)
    auto_resolution_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    priority: Mapped[str] = mapped_column(String(16), default=Priority.MEDIUM)
    priority_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    priority_factors: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Agent outputs (filled in by later milestones)
    classification_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    policy_decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    policy_rule: Mapped[str | None] = mapped_column(String(16), nullable=True)
    classification_rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    classification_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Past cases retrieved as supporting evidence (never the decision itself).
    evidence: Mapped[list | None] = mapped_column(JSON, nullable=True)
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    sentiment: Mapped[str | None] = mapped_column(String(32), nullable=True)
    breach_risk: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Lifecycle
    status: Mapped[str] = mapped_column(String(40), default=Status.SUBMITTED, index=True)
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)
    citizen_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    sla_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"), nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(
        Embedding(get_settings().embedding_dim), nullable=True, deferred=True
    )
    embedding_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    incident: Mapped[Incident | None] = relationship(back_populates="grievances")


class AuditLog(Base):
    """Every state change, tagged with who made it. AI actions use the AI_SYSTEM actor."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[int | None] = mapped_column(
        ForeignKey("grievances.id"), nullable=True, index=True
    )
    actor: Mapped[str] = mapped_column(String(32))
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    action: Mapped[str] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    reasoning: Mapped[str | None] = mapped_column(Text, nullable=True)
    policy_rule: Mapped[str | None] = mapped_column(String(16), nullable=True)
    before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[int | None] = mapped_column(ForeignKey("grievances.id"), nullable=True)
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(32))  # SLA_RISK | ESCALATION | DISPUTE | RECURRENCE
    level: Mapped[str] = mapped_column(String(16), default="SUPERVISOR")
    message: Mapped[str] = mapped_column(Text)
    raised_by: Mapped[str] = mapped_column(String(32))
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class NotificationOutbox(Base):
    """Simulated citizen notifications (email / WhatsApp). Nothing is sent for real."""

    __tablename__ = "notifications_outbox"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[int] = mapped_column(ForeignKey("grievances.id"), index=True)
    channel: Mapped[str] = mapped_column(String(16))  # EMAIL | WHATSAPP | SMS | IN_APP
    language: Mapped[str] = mapped_column(String(8), default="en")
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WebhookEvent(Base):
    """Outbound work orders / escalations and inbound mock department callbacks."""

    __tablename__ = "webhook_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    direction: Mapped[str] = mapped_column(String(8))  # OUT | IN
    mock_webhook_id: Mapped[str] = mapped_column(String(64), index=True)
    event: Mapped[str] = mapped_column(String(64))
    grievance_id: Mapped[int | None] = mapped_column(ForeignKey("grievances.id"), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    forwarded_to: Mapped[str | None] = mapped_column(String(500), nullable=True)
    delivery_status: Mapped[str] = mapped_column(String(32), default="LOGGED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Photo(Base):
    """A photo attached to a complaint. Stored re-encoded, with location and camera data removed."""

    __tablename__ = "photos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[int] = mapped_column(ForeignKey("grievances.id"), index=True)
    kind: Mapped[str] = mapped_column(String(8))  # BEFORE (the problem) | AFTER (the fix)
    uploaded_by: Mapped[str] = mapped_column(String(64))  # "citizen" or a staff username
    content_type: Mapped[str] = mapped_column(String(32))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    size: Mapped[int] = mapped_column(Integer)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    caption: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PhotoAssessment(Base):
    """An AI comparison of before and after photos. Advice for an officer, never a decision."""

    __tablename__ = "photo_assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[int] = mapped_column(ForeignKey("grievances.id"), index=True)
    before_photo_ids: Mapped[list] = mapped_column(JSON)
    after_photo_ids: Mapped[list] = mapped_column(JSON)
    model: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)
    requested_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
