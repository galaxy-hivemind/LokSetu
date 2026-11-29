"""Grievance lifecycle endpoints used by the citizen portal, officer console and agents."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import actions
from app.audit import AuditError
from app.db import get_db
from app.lifecycle import PolicyViolation, TransitionError
from app.models import Grievance, Status
from app.observability import trace_url
from app.schemas import (
    AssignIn,
    CitizenFeedbackIn,
    EscalateIn,
    GrievanceCreate,
    GrievanceOut,
    NotificationOut,
    NotifyIn,
    StatusIn,
)

router = APIRouter(prefix="/grievances", tags=["grievances"])

# Roles allowed to see the identity of citizens in identity-hiding categories.
# M1 reads the role from a header; real auth (JWT) arrives with the officer console.
PRIVILEGED_ROLES = {"supervisor", "admin", "authorised_officer"}
Role = Annotated[str, Header(alias="X-Role")]


def _out(g: Grievance, role: str) -> GrievanceOut:
    out = GrievanceOut.model_validate(g)
    out.trace_url = trace_url(g.trace_id)
    if g.identity_hiding and role not in PRIVILEGED_ROLES:
        out.citizen_name = "[hidden: identity-protected category]" if g.citizen_name else None
        out.citizen_contact = "[hidden]" if g.citizen_contact else None
    return out


def _load(db: Session, ref: str) -> Grievance:
    stmt = select(Grievance).where(
        Grievance.ref_no == ref if not ref.isdigit() else Grievance.id == int(ref)
    )
    g = db.scalar(stmt)
    if g is None:
        raise HTTPException(404, f"Grievance {ref} not found")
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


@router.post("", response_model=GrievanceOut, status_code=201)
def create(body: GrievanceCreate, db: Session = Depends(get_db), role: Role = "citizen"):
    return _out(_run(actions.create_grievance, db, body), role)


@router.get("", response_model=list[GrievanceOut])
def list_grievances(
    status: Status | None = None,
    department_id: str | None = None,
    sensitive: bool | None = None,
    escalated: bool | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    role: Role = "officer",
):
    stmt = select(Grievance).order_by(Grievance.created_at.desc())
    if status:
        stmt = stmt.where(Grievance.status == status)
    if department_id:
        stmt = stmt.where(Grievance.department_id == department_id)
    if sensitive is not None:
        stmt = stmt.where(Grievance.sensitive == sensitive)
    if escalated is not None:
        stmt = stmt.where(Grievance.escalated == escalated)
    return [_out(g, role) for g in db.scalars(stmt.limit(min(limit, 500)))]


@router.get("/{ref}", response_model=GrievanceOut, summary="Get by ref no. (LS-…) or numeric id")
def get(ref: str, db: Session = Depends(get_db), role: Role = "citizen"):
    return _out(_load(db, ref), role)


@router.post("/{ref}/assign", response_model=GrievanceOut)
def assign(ref: str, body: AssignIn, db: Session = Depends(get_db), role: Role = "officer"):
    g = _load(db, ref)
    return _out(
        _run(actions.assign_department, db, g, body.ctx, body.department_id, body.assignee), role
    )


@router.post("/{ref}/status", response_model=GrievanceOut)
def set_status(ref: str, body: StatusIn, db: Session = Depends(get_db), role: Role = "officer"):
    g = _load(db, ref)
    return _out(_run(actions.update_status, db, g, body.status, body.ctx, body.note), role)


@router.post("/{ref}/escalate", response_model=GrievanceOut)
def escalate(ref: str, body: EscalateIn, db: Session = Depends(get_db), role: Role = "officer"):
    g = _load(db, ref)
    _run(actions.escalate, db, g, body.ctx, body.reason, body.level)
    return _out(g, role)


@router.post(
    "/{ref}/confirm", response_model=GrievanceOut, summary="Citizen confirms the resolution"
)
def confirm(
    ref: str, body: CitizenFeedbackIn, db: Session = Depends(get_db), role: Role = "citizen"
):
    g = _load(db, ref)
    return _out(_run(actions.citizen_confirm, db, g, body.note, body.citizen_id), role)


@router.post(
    "/{ref}/dispute", response_model=GrievanceOut, summary="Citizen disputes; case reopens"
)
def dispute(
    ref: str, body: CitizenFeedbackIn, db: Session = Depends(get_db), role: Role = "citizen"
):
    g = _load(db, ref)
    return _out(_run(actions.citizen_dispute, db, g, body.note, body.citizen_id), role)


@router.post(
    "/{ref}/notify", response_model=NotificationOut, summary="Simulated email/WhatsApp update"
)
def notify(ref: str, body: NotifyIn, db: Session = Depends(get_db)):
    g = _load(db, ref)
    return _run(actions.notify_citizen, db, g, body.channel, body.message, body.ctx)
