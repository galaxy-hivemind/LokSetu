"""Incidents, alerts, audit trail, notification outbox and the mock webhook receiver."""

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import actions, auth
from app.auth import CurrentUser
from app.db import get_db
from app.models import (
    Alert,
    AuditLog,
    Department,
    Grievance,
    Incident,
    NotificationOutbox,
    Role,
    WebhookEvent,
)
from app.schemas import AlertOut, AuditOut, IncidentOut, NotificationOut, WebhookEventOut

router = APIRouter()


@router.get("/incidents", response_model=list[IncidentOut], tags=["incidents"])
def list_incidents(
    db: Session = Depends(get_db),
    _: CurrentUser = Depends(auth.require(Role.SUPERVISOR, Role.ADMIN, Role.AGENT)),
):
    out = []
    for inc in db.scalars(select(Incident).order_by(Incident.created_at.desc())):
        item = IncidentOut.model_validate(inc)
        item.grievance_refs = [g.ref_no for g in inc.grievances]
        out.append(item)
    return out


@router.get("/alerts", response_model=list[AlertOut], tags=["alerts"])
def list_alerts(
    open_only: bool = True,
    db: Session = Depends(get_db),
    _: CurrentUser = Depends(auth.require(Role.SUPERVISOR, Role.ADMIN, Role.AGENT)),
):
    stmt = select(Alert).order_by(Alert.created_at.desc())
    if open_only:
        stmt = stmt.where(Alert.acknowledged.is_(False))
    return db.scalars(stmt).all()


@router.post("/alerts/{alert_id}/ack", response_model=AlertOut, tags=["alerts"])
def ack_alert(
    alert_id: int, db: Session = Depends(get_db), user: CurrentUser = Depends(auth.leadership)
):
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Alert not found")
    alert.acknowledged = True
    db.commit()
    return alert


@router.get("/audit", response_model=list[AuditOut], tags=["audit"])
def list_audit(
    grievance_ref: str | None = None,
    actor: str | None = None,
    limit: int = 200,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(auth.staff),
):
    stmt = select(AuditLog).order_by(AuditLog.timestamp, AuditLog.id)
    if grievance_ref:
        g = db.scalar(select(Grievance).where(Grievance.ref_no == grievance_ref))
        if g is None:
            raise HTTPException(404, "Grievance not found")
        auth.ensure_scope(user, g)
        stmt = stmt.where(AuditLog.grievance_id == g.id)
    elif not (user.is_leadership or user.is_agent or user.scope == "all"):
        raise HTTPException(
            403, "Pass grievance_ref to read the audit trail of a case in your department"
        )
    if actor:
        stmt = stmt.where(AuditLog.actor == actor)
    return db.scalars(stmt.limit(min(limit, 1000))).all()


@router.get("/notifications", response_model=list[NotificationOut], tags=["notifications"])
def list_notifications(
    grievance_id: int | None = None,
    db: Session = Depends(get_db),
    _: CurrentUser = Depends(auth.require(Role.SUPERVISOR, Role.ADMIN, Role.AGENT)),
):
    stmt = select(NotificationOutbox).order_by(NotificationOutbox.created_at.desc())
    if grievance_id:
        stmt = stmt.where(NotificationOutbox.grievance_id == grievance_id)
    return db.scalars(stmt).all()


@router.get("/webhooks/events", response_model=list[WebhookEventOut], tags=["webhooks"])
def list_webhook_events(
    mock_webhook_id: str | None = None,
    db: Session = Depends(get_db),
    _: CurrentUser = Depends(auth.require(Role.SUPERVISOR, Role.ADMIN, Role.AGENT)),
):
    stmt = select(WebhookEvent).order_by(WebhookEvent.created_at.desc())
    if mock_webhook_id:
        stmt = stmt.where(WebhookEvent.mock_webhook_id == mock_webhook_id)
    return db.scalars(stmt).all()


@router.post("/webhooks/mock/{mock_webhook_id}", response_model=WebhookEventOut, tags=["webhooks"])
def receive_mock_webhook(
    mock_webhook_id: str,
    payload: dict[str, Any] = Body(default_factory=dict),
    db: Session = Depends(get_db),
    _: CurrentUser = Depends(auth.require(Role.SUPERVISOR, Role.ADMIN, Role.AGENT)),
):
    """Mock department endpoint. Departments (or n8n) call this, e.g. to report 'work done'."""
    if db.scalar(select(Department).where(Department.mock_webhook_id == mock_webhook_id)) is None:
        raise HTTPException(404, "Unknown mock webhook id")
    grievance_id = None
    if ref := payload.get("ref_no"):
        g = db.scalar(select(Grievance).where(Grievance.ref_no == ref))
        grievance_id = g.id if g else None
    evt = WebhookEvent(
        direction="IN",
        mock_webhook_id=mock_webhook_id,
        event=str(payload.get("event", "CALLBACK")),
        grievance_id=grievance_id,
        payload=payload,
    )
    db.add(evt)
    if evt.event == "WORK_COMPLETED" and grievance_id:
        # The department says the work is done. A routine case goes to the citizen for
        # confirmation; a sensitive or human-reviewed case is left for its officer.
        g = db.get(Grievance, grievance_id)
        if actions.is_auto_resolvable(g) and g.status in ("ROUTED", "IN_PROGRESS"):
            actions.auto_resolve(db, g, str(payload.get("note") or "")[:500] or None)
            evt.delivery_status = "AUTO_RESOLVE_ASKED_CITIZEN"
        else:
            evt.delivery_status = "HELD_FOR_HUMAN"
    db.commit()
    return evt
