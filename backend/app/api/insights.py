"""Supervisor insights, the manual proactive scan, and demo helpers."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import scheduler, sla
from app.config import get_settings
from app.db import get_db
from app.models import Grievance, as_utc

router = APIRouter()


@router.get("/insights/bottlenecks", tags=["insights"], summary="Per-department backlog and risk")
def bottlenecks(db: Session = Depends(get_db)):
    return sla.bottlenecks(db)


@router.get("/insights/sla-risk", tags=["insights"], summary="Open cases ranked by breach risk")
def sla_risk(limit: int = 50, db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Grievance)
        .where(Grievance.status.in_([str(s) for s in sla.OPEN_STATUSES]))
        .order_by(Grievance.breach_risk.desc().nulls_last())
        .limit(min(limit, 200))
    )
    return [
        {
            "ref_no": g.ref_no,
            "department_id": g.department_id,
            "priority": g.priority,
            "priority_score": g.priority_score,
            "breach_risk": g.breach_risk,
            "sla_due_at": g.sla_due_at,
            "escalated": g.escalated,
            "note": "Statistical estimate from synthetic history. Not a verified fact.",
        }
        for g in rows
    ]


@router.post("/alerts/scan", tags=["alerts"], summary="Run the proactive SLA scan now")
def scan_now():
    return scheduler.run_scans()


@router.post("/demo/age/{ref}", tags=["demo"], summary="Demo only: move a case back in time")
def age_case(ref: str, days: float, db: Session = Depends(get_db)):
    """Pretend a case was filed `days` ago so a recorded demo can show a proactive alert."""
    if not get_settings().demo_mode:
        raise HTTPException(404, "Demo mode is off (set DEMO_MODE=true)")
    g = db.scalar(select(Grievance).where(Grievance.ref_no == ref))
    if g is None:
        raise HTTPException(404, "Grievance not found")
    shift = timedelta(days=days)
    g.created_at = as_utc(g.created_at) - shift
    g.sla_due_at = as_utc(g.sla_due_at) - shift
    db.commit()
    return {"ref_no": g.ref_no, "created_at": g.created_at, "sla_due_at": g.sla_due_at}
