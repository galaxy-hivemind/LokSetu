"""Predictive intelligence: SLA breach risk, proactive escalation, recurrence, bottlenecks.

Risk model (empirical survival, no black box): among resolved history cases of the same
category (and taluka when there are enough), take those that took at least as long as the open
case has already waited, and measure how many ran past the SLA. The estimate is shrunk toward the
all-category rate, so thin data cannot produce extreme scores.

    risk = (breaches + 4 * prior) / (n + 4)

An open case raises a proactive alert when at least half its SLA window has passed, the SLA
has not yet been breached, and risk is at or above the threshold. Alerts come from the system
(not the LLM), are logged under SYSTEM_SCHEDULER with the numbers behind them, and are never
presented as verified facts.
"""

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import actions
from app.config import get_settings
from app.models import (
    Actor,
    Alert,
    Department,
    Grievance,
    HistoryCase,
    Status,
    as_utc,
    utcnow,
)
from app.observability import annotate, observe, root_observe
from app.schemas import ActorContext

OPEN_STATUSES = [
    Status.SUBMITTED,
    Status.ROUTED,
    Status.HUMAN_REVIEW,
    Status.IN_PROGRESS,
    Status.REOPENED,
]
PRIOR_WEIGHT = 4
MIN_TALUKA_SAMPLES = 8
MODEL_NAME = "empirical-survival-v1"


@dataclass
class Risk:
    risk: float
    basis: str
    samples: int
    median_days: float | None = None
    p80_days: float | None = None


def _quantile(values: list[int], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return float(ordered[min(len(ordered) - 1, math.ceil(q * len(ordered)) - 1)])


class SlaModel:
    def __init__(self, db: Session):
        self.by_category: dict[str, list[int]] = defaultdict(list)
        self.by_cat_taluka: dict[tuple[str, str], list[int]] = defaultdict(list)
        self.all: list[tuple[int, int]] = []  # (duration, sla_days)
        for c in db.scalars(select(HistoryCase).where(HistoryCase.resolution_date.is_not(None))):
            d = c.resolution_days
            if d is None or d < 0:
                continue
            self.by_category[c.category_id].append(d)
            self.by_cat_taluka[(c.category_id, c.taluka)].append(d)
            self.all.append((d, c.sla_days))

    def _prior(self, elapsed: int) -> float:
        cond = [(d, s) for d, s in self.all if d >= elapsed]
        if not cond:
            return 1.0
        return sum(1 for d, s in cond if d > s) / len(cond)

    def risk(
        self, category_id: str, sla_days: float, elapsed_days: float, taluka: str | None = None
    ) -> Risk:
        if elapsed_days > sla_days:
            return Risk(1.0, "SLA already breached", 0)
        samples = self.by_cat_taluka.get((category_id, taluka or ""), [])
        scope = f"{category_id} in {taluka}"
        if len(samples) < MIN_TALUKA_SAMPLES:
            samples, scope = self.by_category.get(category_id, []), category_id
        waited = int(elapsed_days)
        cond = [d for d in samples if d >= waited]
        breaches = sum(1 for d in cond if d > sla_days)
        risk = (breaches + PRIOR_WEIGHT * self._prior(waited)) / (len(cond) + PRIOR_WEIGHT)
        basis = (
            f"{breaches} of {len(cond)} past {scope} cases that were still open after "
            f"{waited} day(s) ran past the {sla_days:g}-day SLA"
        )
        return Risk(
            round(min(1.0, risk), 3),
            basis,
            len(cond),
            _quantile(samples, 0.5),
            _quantile(samples, 0.8),
        )


def elapsed_days(g: Grievance, now: datetime) -> float:
    return (now - as_utc(g.created_at)).total_seconds() / 86400


def sla_days_of(g: Grievance) -> float:
    return max((as_utc(g.sla_due_at) - as_utc(g.created_at)).total_seconds() / 86400, 0.01)


def assess(model: SlaModel, g: Grievance, now: datetime | None = None) -> Risk:
    now = now or utcnow()
    return model.risk(g.category_id, sla_days_of(g), elapsed_days(g, now), g.taluka)


@dataclass
class ScanResult:
    evaluated: int = 0
    alerts: list[Alert] = field(default_factory=list)


def _has_alert(db: Session, g: Grievance, kind: str) -> bool:
    return (
        db.scalar(select(Alert.id).where(Alert.grievance_id == g.id, Alert.kind == kind).limit(1))
        is not None
    )


@root_observe(name="scan-sla-risk", as_type="agent", capture_input=False, capture_output=False)
def scan_sla(db: Session, now: datetime | None = None) -> ScanResult:
    """Score every open case; raise escalation alerts before a breach happens."""
    now = now or utcnow()
    threshold = get_settings().sla_risk_threshold
    model = SlaModel(db)
    result = ScanResult()
    open_cases = db.scalars(
        select(Grievance).where(Grievance.status.in_([str(s) for s in OPEN_STATUSES]))
    )
    for g in open_cases.all():
        result.evaluated += 1
        risk = assess(model, g, now)
        g.breach_risk = risk.risk
        total = sla_days_of(g)
        used = elapsed_days(g, now)
        if used > total:
            kind, level, headline = "SLA_BREACHED", "DISTRICT", "SLA breached"
        elif used / total >= 0.5 and risk.risk >= threshold:
            kind, level, headline = "SLA_RISK", "SUPERVISOR", "SLA breach likely"
        else:
            continue
        if _has_alert(db, g, kind):
            continue
        reason = (
            f"{headline}: {used:.1f} of {total:g} SLA days used, estimated risk {risk.risk:.0%}. "
            f"{risk.basis}. Statistical estimate from synthetic history, not a verified fact."
        )
        ctx = ActorContext(actor=Actor.SYSTEM_SCHEDULER, model=MODEL_NAME, reasoning=reason)
        result.alerts.append(actions.escalate(db, g, ctx, reason, level=level, kind=kind))
    db.commit()
    annotate(
        input={"risk_threshold": threshold, "open_statuses": [str(x) for x in OPEN_STATUSES]},
        output={"evaluated": result.evaluated, "alerts_raised": len(result.alerts)},
        metadata={"model": MODEL_NAME, "trigger": "scheduler"},
    )
    return result


RECURRENCE_DAYS = 90
RECURRENCE_MIN_CASES = 3


@observe(name="scan-recurrence", as_type="chain", capture_input=False, capture_output=False)
def scan_recurrence(db: Session, now: datetime | None = None) -> list[Alert]:
    """Flag locality + category pairs that keep coming back (chronic issues)."""
    now = now or utcnow()
    since = (now - timedelta(days=RECURRENCE_DAYS)).date()
    keys: dict[tuple[str, str, str], int] = defaultdict(int)
    for c in db.scalars(select(HistoryCase).where(HistoryCase.submission_date >= since)):
        if c.locality:
            keys[(c.category_id, c.taluka, c.locality.strip().lower())] += 1
    live = db.scalars(
        select(Grievance).where(Grievance.status.in_([str(s) for s in OPEN_STATUSES]))
    )
    latest: dict[tuple[str, str, str], Grievance] = {}
    for g in live.all():
        if g.locality and as_utc(g.created_at) >= now - timedelta(days=RECURRENCE_DAYS):
            key = (g.category_id, g.taluka, g.locality.strip().lower())
            keys[key] += 1
            latest[key] = g
    alerts = []
    for key, g in latest.items():
        if keys[key] < RECURRENCE_MIN_CASES:
            continue
        tag = f"RECURRING[{key[0]}|{key[1]}|{key[2]}]"
        exists = db.scalar(
            select(Alert.id).where(Alert.kind == "RECURRENCE", Alert.message.contains(tag)).limit(1)
        )
        if exists:
            continue
        reason = (
            f"{tag} {keys[key]} reports of this issue in {g.locality}, {g.taluka} within "
            f"{RECURRENCE_DAYS} days: a chronic problem that may need a root-cause fix."
        )
        ctx = ActorContext(actor=Actor.SYSTEM_SCHEDULER, model=MODEL_NAME, reasoning=reason)
        alerts.append(actions.escalate(db, g, ctx, reason, level="DISTRICT", kind="RECURRENCE"))
    return alerts


def bottlenecks(db: Session) -> list[dict]:
    """Per-department view for supervisors: backlog, risk and how history compares to the SLA."""
    threshold = get_settings().sla_risk_threshold
    depts = {d.department_id: d for d in db.scalars(select(Department))}
    stats: dict[str, dict] = {
        did: {"open": 0, "at_risk": 0, "breached": 0, "escalated": 0, "risks": []} for did in depts
    }
    for g in db.scalars(
        select(Grievance).where(Grievance.status.in_([str(s) for s in OPEN_STATUSES]))
    ):
        s = stats[g.department_id]
        s["open"] += 1
        s["escalated"] += int(g.escalated)
        if g.breach_risk is not None:
            s["risks"].append(g.breach_risk)
            s["at_risk"] += int(g.breach_risk >= threshold)
        s["breached"] += int(utcnow() > as_utc(g.sla_due_at))
    hist: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for c in db.scalars(select(HistoryCase).where(HistoryCase.resolution_date.is_not(None))):
        if c.resolution_days is not None:
            hist[c.department_id].append((c.resolution_days, c.sla_days))
    rows = []
    for did, s in stats.items():
        h = hist.get(did, [])
        rows.append(
            {
                "department_id": did,
                "department": depts[did].department_name,
                "open_cases": s["open"],
                "at_risk": s["at_risk"],
                "breached": s["breached"],
                "escalated": s["escalated"],
                "avg_breach_risk": round(sum(s["risks"]) / len(s["risks"]), 3)
                if s["risks"]
                else None,
                "historical_cases": len(h),
                "historical_median_days": _quantile([d for d, _ in h], 0.5),
                "historical_sla_breach_rate": round(sum(1 for d, sl in h if d > sl) / len(h), 3)
                if h
                else None,
            }
        )
    key = lambda r: (r["at_risk"], r["historical_sla_breach_rate"] or 0)  # noqa: E731
    return sorted(rows, key=key, reverse=True)


def initial_risk(db: Session, g: Grievance) -> Risk:
    return assess(SlaModel(db), g)
