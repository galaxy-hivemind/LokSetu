"""Supervisor insights, the manual proactive scan, and demo helpers."""

import hmac
from collections import Counter
from datetime import timedelta

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import auth, scheduler, sla
from app.agents.text import TALUKAS
from app.auth import CurrentUser
from app.config import get_settings
from app.db import get_db
from app.models import Alert, Category, Grievance, Role, as_utc

router = APIRouter()


@router.get("/insights/bottlenecks", tags=["insights"], summary="Per-department backlog and risk")
def bottlenecks(
    db: Session = Depends(get_db),
    _: CurrentUser = Depends(auth.require(Role.SUPERVISOR, Role.ADMIN, Role.AGENT)),
):
    return sla.bottlenecks(db)


@router.get("/insights/sla-risk", tags=["insights"], summary="Open cases ranked by breach risk")
def sla_risk(
    limit: int = 50,
    db: Session = Depends(get_db),
    _: CurrentUser = Depends(auth.require(Role.SUPERVISOR, Role.ADMIN, Role.AGENT)),
):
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


@router.get(
    "/ops/cron/scan",
    tags=["alerts"],
    summary="Scheduled deadline scan (Vercel Cron). Needs CRON_SECRET as a bearer token",
)
def cron_scan(authorization: str | None = Header(default=None)):
    secret = get_settings().cron_secret
    given = (authorization or "").removeprefix("Bearer ").strip()
    if not secret or not hmac.compare_digest(given.encode(), secret.encode()):
        raise HTTPException(401, "Not allowed")
    return scheduler.run_scans()


@router.post("/alerts/scan", tags=["alerts"], summary="Run the proactive SLA scan now")
def scan_now(_: CurrentUser = Depends(auth.require(Role.SUPERVISOR, Role.ADMIN, Role.AGENT))):
    return scheduler.run_scans()


@router.post("/demo/age/{ref}", tags=["demo"], summary="Demo only: move a case back in time")
def age_case(
    ref: str, days: float, db: Session = Depends(get_db), _: CurrentUser = Depends(auth.admin_only)
):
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


@router.get("/insights/summary", tags=["insights"], summary="Headline numbers for the supervisor")
def summary(
    db: Session = Depends(get_db),
    _: CurrentUser = Depends(auth.require(Role.SUPERVISOR, Role.ADMIN, Role.AGENT)),
):
    threshold = get_settings().sla_risk_threshold
    by_status = {
        k: v
        for k, v in db.execute(select(Grievance.status, func.count()).group_by(Grievance.status))
    }
    by_policy = {
        k: v
        for k, v in db.execute(
            select(Grievance.policy_decision, func.count()).group_by(Grievance.policy_decision)
        )
    }
    open_cases = db.scalars(
        select(Grievance).where(Grievance.status.in_([str(s) for s in sla.OPEN_STATUSES]))
    ).all()
    alerts = {
        k: v
        for k, v in db.execute(
            select(Alert.kind, func.count())
            .where(Alert.acknowledged.is_(False))
            .group_by(Alert.kind)
        )
    }
    return {
        "total": sum(by_status.values()),
        "open": len(open_cases),
        "by_status": by_status,
        "auto_routed": by_policy.get("AUTO_ROUTE", 0),
        "human_review": by_policy.get("HUMAN_REVIEW", 0),
        "sensitive_open": sum(1 for g in open_cases if g.sensitive),
        "escalated_open": sum(1 for g in open_cases if g.escalated),
        "at_risk": sum(1 for g in open_cases if (g.breach_risk or 0) >= threshold),
        "open_alerts_by_kind": alerts,
        "duplicate_groups": db.scalar(select(func.count(func.distinct(Grievance.incident_id))))
        or 0,
    }


@router.get(
    "/insights/geo",
    tags=["insights"],
    summary="Per-taluka numbers for the district map (every taluka is listed, even with no cases)",
)
def geo(
    db: Session = Depends(get_db),
    _: CurrentUser = Depends(auth.require(Role.SUPERVISOR, Role.ADMIN, Role.AGENT)),
):
    threshold = get_settings().sla_risk_threshold
    names = {c.category_id: c.subcategory for c in db.scalars(select(Category))}
    rows: dict[str, dict] = {
        t: {
            "taluka": t,
            "open_cases": 0,
            "at_risk": 0,
            "sensitive_open": 0,
            "escalated_open": 0,
            "incident_groups": set(),
            "risks": [],
            "top_priority_score": 0.0,
            "categories": Counter(),
            "open_alerts": 0,
            "repeated_issue": False,
        }
        for t in TALUKAS
    }
    open_cases = db.scalars(
        select(Grievance).where(Grievance.status.in_([str(s) for s in sla.OPEN_STATUSES]))
    ).all()
    by_id = {}
    for g in open_cases:
        r = rows.get(g.taluka)
        if r is None:
            continue
        by_id[g.id] = r
        r["open_cases"] += 1
        r["at_risk"] += int((g.breach_risk or 0) >= threshold)
        r["sensitive_open"] += int(g.sensitive)
        r["escalated_open"] += int(g.escalated)
        if g.incident_id:
            r["incident_groups"].add(g.incident_id)
        if g.breach_risk is not None:
            r["risks"].append(g.breach_risk)
        r["top_priority_score"] = max(r["top_priority_score"], g.priority_score or 0)
        r["categories"][names.get(g.category_id, g.category_id)] += 1
    for a in db.scalars(select(Alert).where(Alert.acknowledged.is_(False))):
        r = by_id.get(a.grievance_id)
        if r is None:
            continue
        r["open_alerts"] += 1
        r["repeated_issue"] = r["repeated_issue"] or a.kind == "RECURRENCE"
    out = []
    for t in TALUKAS:
        r = rows[t]
        risks = r["risks"]
        out.append(
            {
                "taluka": t,
                "open_cases": r["open_cases"],
                "at_risk": r["at_risk"],
                "sensitive_open": r["sensitive_open"],
                "escalated_open": r["escalated_open"],
                "incident_groups": len(r["incident_groups"]),
                "avg_breach_risk": round(sum(risks) / len(risks), 3) if risks else None,
                "top_priority_score": r["top_priority_score"] or None,
                "top_categories": [
                    {"category": c, "count": n} for c, n in r["categories"].most_common(3)
                ],
                "open_alerts": r["open_alerts"],
                "repeated_issue": r["repeated_issue"],
            }
        )
    return out
