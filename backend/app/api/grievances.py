"""Grievance lifecycle endpoints used by the citizen portal, officer console and agents."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import actions, auth, refs
from app.audit import AuditError
from app.auth import CurrentUser
from app.config import demo_sign_in_enabled
from app.db import get_db
from app.lifecycle import PolicyViolation, TransitionError
from app.models import (
    Actor,
    AuditLog,
    Department,
    Grievance,
    NotificationOutbox,
    Photo,
    PhotoAssessment,
    Status,
    WebhookEvent,
)
from app.observability import trace_url
from app.schemas import (
    AssignIn,
    CaseFile,
    CitizenFeedbackIn,
    EscalateIn,
    GrievanceCreate,
    GrievanceOut,
    IncidentMember,
    NotificationOut,
    NotifyIn,
    StatusIn,
    TimelineOut,
    WorkflowEvent,
)

router = APIRouter(prefix="/grievances", tags=["grievances"])

NOT_FOUND_FOR_CITIZEN = "No complaint matches that reference number and access code."


def _out(g: Grievance, user: CurrentUser) -> GrievanceOut:
    out = GrievanceOut.model_validate(g)
    out.trace_url = trace_url(g.trace_id)
    if g.identity_hiding and not auth.can_see_identity(user, g):
        out.citizen_name = "[hidden: identity-protected category]" if g.citizen_name else None
        out.citizen_contact = "[hidden]" if g.citizen_contact else None
    elif demo_sign_in_enabled() and g.citizen_contact and not g.citizen_contact.startswith("demo"):
        # One-click demo sign-in means anyone can open this: never show a whole phone number.
        out.citizen_contact = f"••••••{g.citizen_contact[-2:]}"
    return out


def _load(db: Session, ref: str) -> Grievance:
    stmt = select(Grievance).where(
        Grievance.ref_no == ref if not ref.isdigit() else Grievance.id == int(ref)
    )
    g = db.scalar(stmt)
    if g is None:
        raise HTTPException(404, f"Grievance {ref} not found")
    return g


def _load_scoped(db: Session, ref: str, user: CurrentUser) -> Grievance:
    g = _load(db, ref)
    auth.ensure_scope(user, g)
    return g


def _load_for_citizen(db: Session, ref: str, code: str | None) -> Grievance:
    """Citizens prove they own a complaint with its access code. Wrong code looks like no match."""
    # "000042" or "42" works as well as "LS-2026-000042": the phone line only reads out digits.
    g = next((c for c in refs.candidates(db, ref) if auth.codes_match(code, c.access_code)), None)
    if g is None:
        raise HTTPException(404, NOT_FOUND_FOR_CITIZEN)
    return g


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except PolicyViolation as exc:
        raise HTTPException(403, str(exc)) from exc
    except (TransitionError, AuditError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except actions.NotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post(
    "", response_model=GrievanceOut, status_code=201, summary="Staff or agent: create a ticket"
)
def create(
    body: GrievanceCreate, db: Session = Depends(get_db), user: CurrentUser = Depends(auth.staff)
):
    body.ctx = auth.actor_for(user, body.ctx)
    return _out(_run(actions.create_grievance, db, body), user)


@router.get("", response_model=list[GrievanceOut])
def list_grievances(
    status: Status | None = None,
    department_id: str | None = None,
    sensitive: bool | None = None,
    escalated: bool | None = None,
    incident_id: int | None = None,
    q: str | None = None,
    sort: Literal["newest", "priority", "risk"] = "newest",
    limit: int = 100,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(auth.staff),
):
    order = {
        "newest": Grievance.created_at.desc(),
        "priority": Grievance.priority_score.desc().nulls_last(),
        "risk": Grievance.breach_risk.desc().nulls_last(),
    }[sort]
    stmt = select(Grievance).order_by(order, Grievance.created_at.desc())
    if incident_id is not None:
        stmt = stmt.where(Grievance.incident_id == incident_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            Grievance.ref_no.ilike(like)
            | Grievance.description.ilike(like)
            | Grievance.locality.ilike(like)
            | Grievance.taluka.ilike(like)
        )
    if not (user.is_leadership or user.is_agent or user.scope == "all"):
        stmt = stmt.where(
            Grievance.department_id == user.department_id
        )  # department-scoped officer
    if status:
        stmt = stmt.where(Grievance.status == status)
    if department_id:
        stmt = stmt.where(Grievance.department_id == department_id)
    if sensitive is not None:
        stmt = stmt.where(Grievance.sensitive == sensitive)
    if escalated is not None:
        stmt = stmt.where(Grievance.escalated == escalated)
    return [_out(g, user) for g in db.scalars(stmt.limit(min(limit, 500)))]


_ACTOR_KIND = {
    Actor.AI_SYSTEM: "AI assistant",
    Actor.HUMAN_OFFICER: "Officer",
    Actor.CITIZEN: "You",
    Actor.SYSTEM_SCHEDULER: "System",
}


def _event_label(entry: AuditLog, db: Session) -> str | None:
    """Plain-language label for a citizen. Internal reasoning is never shown."""
    after = entry.after or {}
    match entry.action:
        case "create_grievance":
            return "Complaint registered"
        case "assign_department":
            dept = db.get(Department, after.get("department_id", ""))
            where = dept.department_name if dept else "the responsible department"
            return f"Sent to {where}"
        case "policy_decision":
            if after.get("decision") == "HUMAN_REVIEW":
                return "Sent for review by an officer"
            return "Routed automatically"
        case "update_status":
            return "Status changed to " + str(after.get("status", "")).replace("_", " ").title()
        case "escalate":
            return "Escalated to a supervisor"
        case "auto_resolve":
            return "The department reported the work done; you were asked to confirm"
        case "auto_close":
            return "Closed after you confirmed it is solved"
        case "phone_callback":
            if after.get("purpose") == "CLOSED":
                return "LokSetu called you to say the case was closed"
            return "LokSetu called you to ask whether the work is finished"
        case "citizen_confirm":
            return "You confirmed the resolution"
        case "citizen_dispute":
            return "You disputed the resolution; the case was reopened"
        case "link_to_incident":
            return "Linked with other reports of the same issue"
        case "add_photo":
            if entry.actor == Actor.CITIZEN:
                return "You added a photo of the problem"
            return (
                "A photo of the finished work was added"
                if after.get("kind") == "AFTER"
                else "A photo was added"
            )
    return None


@router.get(
    "/{ref}/timeline",
    response_model=TimelineOut,
    summary="Citizen: progress timeline (reference number plus access code)",
)
def timeline(
    ref: str, code: str = Query(min_length=4, max_length=12), db: Session = Depends(get_db)
):
    g = _load_for_citizen(db, ref, code)
    entries = db.scalars(
        select(AuditLog)
        .where(AuditLog.grievance_id == g.id)
        .order_by(AuditLog.timestamp, AuditLog.id)
    ).all()
    events = [
        WorkflowEvent(at=e.timestamp, label=label, by=_ACTOR_KIND.get(e.actor, "System"))
        for e in entries
        if (label := _event_label(e, db))
    ]
    dept = db.get(Department, g.department_id)
    return TimelineOut(
        ref_no=g.ref_no,
        status=g.status,
        department=dept.department_name if dept else g.department_id,
        sla_due_at=g.sla_due_at,
        awaiting_citizen=g.status == Status.RESOLVED_PENDING_CONFIRMATION,
        human_review=g.status == Status.HUMAN_REVIEW,
        events=events,
    )


@router.get(
    "/{ref}/case",
    response_model=CaseFile,
    summary="Officer case file: grievance, AI reasoning, audit trail, duplicates, actions taken",
)
def case_file(ref: str, db: Session = Depends(get_db), user: CurrentUser = Depends(auth.humans)):
    g = _load_scoped(db, ref, user)
    members = []
    if g.incident_id:
        members = [
            IncidentMember.model_validate(m, from_attributes=True)
            for m in g.incident.grievances
            if m.id != g.id
        ]
    audit = db.scalars(
        select(AuditLog)
        .where(AuditLog.grievance_id == g.id)
        .order_by(AuditLog.timestamp, AuditLog.id)
    ).all()
    notes = db.scalars(
        select(NotificationOutbox).where(NotificationOutbox.grievance_id == g.id)
    ).all()
    hooks = db.scalars(select(WebhookEvent).where(WebhookEvent.grievance_id == g.id)).all()
    photos = db.scalars(select(Photo).where(Photo.grievance_id == g.id).order_by(Photo.id)).all()
    assessments = db.scalars(
        select(PhotoAssessment)
        .where(PhotoAssessment.grievance_id == g.id)
        .order_by(PhotoAssessment.id)
    ).all()
    return CaseFile(
        grievance=_out(g, user),
        incident_members=members,
        audit=audit,
        notifications=notes,
        webhooks=hooks,
        photos=photos,
        photo_assessments=assessments,
    )


@router.get(
    "/{ref}", response_model=GrievanceOut, summary="Staff: get by ref no. (LS-…) or numeric id"
)
def get(ref: str, db: Session = Depends(get_db), user: CurrentUser = Depends(auth.staff)):
    return _out(_load_scoped(db, ref, user), user)


@router.post("/{ref}/assign", response_model=GrievanceOut)
def assign(
    ref: str, body: AssignIn, db: Session = Depends(get_db), user: CurrentUser = Depends(auth.staff)
):
    g = _load_scoped(db, ref, user)
    ctx = auth.actor_for(user, body.ctx)
    return _out(
        _run(actions.assign_department, db, g, ctx, body.department_id, body.assignee), user
    )


@router.post("/{ref}/status", response_model=GrievanceOut)
def set_status(
    ref: str, body: StatusIn, db: Session = Depends(get_db), user: CurrentUser = Depends(auth.staff)
):
    g = _load_scoped(db, ref, user)
    ctx = auth.actor_for(user, body.ctx)
    return _out(_run(actions.update_status, db, g, body.status, ctx, body.note), user)


@router.post("/{ref}/escalate", response_model=GrievanceOut)
def escalate(
    ref: str,
    body: EscalateIn,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(auth.staff),
):
    g = _load_scoped(db, ref, user)
    _run(actions.escalate, db, g, auth.actor_for(user, body.ctx), body.reason, body.level)
    return _out(g, user)


@router.post(
    "/{ref}/confirm", response_model=GrievanceOut, summary="Citizen confirms the resolution"
)
def confirm(ref: str, body: CitizenFeedbackIn, db: Session = Depends(get_db)):
    g = _load_for_citizen(db, ref, body.code)
    out = _run(actions.citizen_confirm, db, g, body.note, None)
    return _citizen_view(out)


@router.post(
    "/{ref}/dispute", response_model=GrievanceOut, summary="Citizen disputes; case reopens"
)
def dispute(ref: str, body: CitizenFeedbackIn, db: Session = Depends(get_db)):
    g = _load_for_citizen(db, ref, body.code)
    out = _run(actions.citizen_dispute, db, g, body.note, None)
    return _citizen_view(out)


@router.post(
    "/{ref}/notify", response_model=NotificationOut, summary="Simulated email/WhatsApp update"
)
def notify(
    ref: str, body: NotifyIn, db: Session = Depends(get_db), user: CurrentUser = Depends(auth.staff)
):
    g = _load_scoped(db, ref, user)
    return _run(
        actions.notify_citizen, db, g, body.channel, body.message, auth.actor_for(user, body.ctx)
    )


def _citizen_view(g: Grievance) -> GrievanceOut:
    """What a citizen gets back after confirming or disputing: no internal AI fields."""
    out = GrievanceOut.model_validate(g)
    out.priority_factors = out.evidence = out.classification_rationale = None
    out.classification_model = out.ai_summary = out.sentiment = out.trace_id = None
    out.citizen_name = out.citizen_contact = None
    return out
