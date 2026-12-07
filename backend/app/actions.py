"""Backend actions shared by the API and (from M2) the Action Agent's tools.

Every function writes an audit entry and is traced, so an agent calling these as tools
produces the Intake -> Policy -> Action trace judges expect.
"""

import logging
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit, policy
from app.agents import text as T
from app.auth import new_access_code
from app.config import get_settings
from app.lifecycle import PolicyViolation, check_transition
from app.models import (
    Actor,
    Alert,
    Category,
    Department,
    Grievance,
    NotificationOutbox,
    Status,
    WebhookEvent,
)
from app.observability import annotate, current_trace_id, observe, score
from app.schemas import ActorContext, GrievanceCreate

log = logging.getLogger(__name__)


class NotFound(LookupError):
    pass


def _snapshot(g: Grievance) -> dict:
    return {
        "status": g.status,
        "department_id": g.department_id,
        "assignee": g.assignee,
        "escalated": g.escalated,
        "citizen_confirmed": g.citizen_confirmed,
    }


def get_category(db: Session, category_id: str) -> Category:
    cat = db.get(Category, category_id)
    if cat is None:
        raise NotFound(f"Unknown category_id {category_id}")
    return cat


def get_department(db: Session, department_id: str) -> Department:
    dept = db.get(Department, department_id)
    if dept is None:
        raise NotFound(f"Unknown department_id {department_id}")
    return dept


def _next_ref_no(db: Session) -> str:
    year = datetime.now(UTC).year
    seq = (db.scalar(select(func.max(Grievance.id))) or 0) + 1
    return f"LS-{year}-{seq:06d}"


@observe(name="create-grievance", as_type="tool", capture_input=False, capture_output=False)
def create_grievance(db: Session, data: GrievanceCreate) -> Grievance:
    if not data.citizen_confirmed_draft:
        raise ValueError("The citizen must confirm the structured draft before a ticket is created")
    cat = get_category(db, data.category_id)
    dept = get_department(db, cat.responsible_department_id)
    if dept.jurisdiction_talukas and data.taluka not in dept.jurisdiction_talukas:
        raise ValueError(f"Taluka '{data.taluka}' is outside {dept.department_name}'s jurisdiction")

    now = datetime.now(UTC)
    g = Grievance(
        ref_no=_next_ref_no(db),
        access_code=new_access_code(numeric=data.channel == "phone"),
        channel=data.channel,
        citizen_name=data.citizen_name,
        citizen_contact=data.citizen_contact,
        language=data.language,
        original_text=data.original_text,
        transcript=data.transcript,
        description=data.description or data.original_text,
        taluka=data.taluka,
        locality=data.locality,
        urgency=data.urgency,
        category_id=cat.category_id,
        department_id=dept.department_id,
        # Policy flags are copied from the Category Master, the source of truth.
        sensitive=cat.sensitive,
        identity_hiding=cat.identity_hiding,
        auto_resolution_allowed=cat.auto_resolution_allowed,
        priority=cat.default_priority,
        classification_confidence=data.classification_confidence,
        status=Status.SUBMITTED,
        sla_due_at=now + timedelta(days=cat.sla_days),
        trace_id=current_trace_id(),
    )
    db.add(g)
    db.flush()
    audit.record(db, data.ctx, "create_grievance", g.id, after=_snapshot(g))
    db.commit()
    return g


@observe(name="record-policy-decision", as_type="tool", capture_input=False, capture_output=False)
def record_policy(
    db: Session,
    g: Grievance,
    decision,
    ctx: ActorContext,
    ai_summary: str | None = None,
    sentiment: str | None = None,
    evidence: list | None = None,
    rationale: str | None = None,
    model: str | None = None,
) -> Grievance:
    """Store the policy gate's decision and the exact rule on the grievance, and audit it."""
    before = {"sensitive": g.sensitive, "policy_decision": g.policy_decision}
    g.policy_decision = decision.decision
    g.policy_rule = decision.rule_id
    g.ai_summary = ai_summary
    g.sentiment = sentiment
    g.evidence = evidence
    g.classification_rationale = rationale
    g.classification_model = model
    if decision.sensitive_override:
        # Rule P6: treat this case as sensitive even though its category is not.
        g.sensitive = True
        g.identity_hiding = True
        g.auto_resolution_allowed = False
        g.priority = "CRITICAL"
    audit.record(
        db,
        ctx,
        "policy_decision",
        g.id,
        before=before,
        after=decision.as_dict(),
        policy_rule=decision.rule_id,
    )
    db.commit()
    return g


@observe(name="assign-department", as_type="tool", capture_input=False, capture_output=False)
def assign_department(
    db: Session,
    g: Grievance,
    ctx: ActorContext,
    department_id: str | None = None,
    assignee: str | None = None,
    force_human: bool = False,
) -> Grievance:
    cat = get_category(db, g.category_id)
    dept = get_department(db, department_id or cat.responsible_department_id)
    before = _snapshot(g)
    g.department_id = dept.department_id
    g.assignee = assignee or (
        cat.default_assignee
        if dept.department_id == cat.responsible_department_id
        else f"{dept.department_name} - Duty Officer (Demo)"
    )
    # Sensitive / identity-hiding / non-auto categories always wait for a human.
    needs_human = force_human or g.sensitive or g.identity_hiding or not g.auto_resolution_allowed
    target = Status.HUMAN_REVIEW if needs_human else Status.ROUTED
    if g.status in (Status.SUBMITTED, Status.REOPENED) or (
        g.status == Status.HUMAN_REVIEW
        and target == Status.ROUTED
        and ctx.actor == Actor.HUMAN_OFFICER
    ):
        check_transition(g, target, ctx.actor)
        g.status = target
    audit.record(db, ctx, "assign_department", g.id, before=before, after=_snapshot(g))
    dispatch_webhook(
        db,
        dept,
        "WORK_ORDER_CREATED",
        g,
        {
            "ref_no": g.ref_no,
            "category_id": g.category_id,
            "assignee": g.assignee,
            "sla_due_at": g.sla_due_at.isoformat(),
            "priority": g.priority,
        },
    )
    db.commit()
    return g


@observe(name="update-status", as_type="tool", capture_input=False, capture_output=False)
def update_status(
    db: Session, g: Grievance, target: Status, ctx: ActorContext, note: str | None = None
) -> Grievance:
    check_transition(g, target, ctx.actor, note)
    before = _snapshot(g)
    g.status = target
    audit.record(
        db, ctx, "update_status", g.id, before=before, after={**_snapshot(g), "note": note}
    )
    db.commit()
    if target == Status.RESOLVED_PENDING_CONFIRMATION:
        _call_back(db, g, "WORK_DONE")
    elif target == Status.CLOSED and ctx.actor != Actor.AI_SYSTEM and not g.citizen_confirmed:
        # An officer closed it without the citizen's word: ring them so they can still object.
        _call_back(db, g, "CLOSED")
    return g


def _call_back(db: Session, g: Grievance, purpose: str) -> None:
    """Phone the citizen if they filed by phone. Never undoes the status change."""
    from app import callbacks  # imported here: callbacks is optional to everything else

    try:
        callbacks.call_citizen(db, g, purpose)
    except Exception:
        db.rollback()
        log.exception("Call-back for %s could not be queued", g.ref_no)


AUTO_RESOLVE_MODEL = "auto-resolution-v1"


def is_auto_resolvable(g: Grievance) -> bool:
    """A routine case: the policy gate auto-routed it and the Category Master allows it."""
    return (
        g.policy_decision == policy.AUTO_ROUTE
        and g.auto_resolution_allowed
        and not g.sensitive
        and not g.identity_hiding
    )


@observe(name="auto-resolve-routine", as_type="tool", capture_input=False, capture_output=False)
def auto_resolve(db: Session, g: Grievance, department_note: str | None = None) -> Grievance:
    """The department reported the work done: ask the citizen to confirm. Routine cases only.

    The AI does not decide the problem is solved. It only moves the case to "waiting for the
    citizen" and tells them. The case closes when the citizen confirms, and never for a sensitive
    or human-reviewed case (the guards in `lifecycle.check_transition` refuse those).
    """
    if not is_auto_resolvable(g):
        raise PolicyViolation("This case is not eligible for automatic resolution")
    if g.status not in (Status.ROUTED, Status.IN_PROGRESS):
        raise ValueError(f"Cannot ask for confirmation while the case is {g.status}")
    ctx = ActorContext(
        actor=Actor.AI_SYSTEM,
        model=AUTO_RESOLVE_MODEL,
        confidence=g.classification_confidence or 0.0,
        reasoning="The department reported the work done. This category allows auto-resolution, "
        "so the citizen is asked to confirm. Nothing closes until they do.",
    )
    for target in (Status.IN_PROGRESS, Status.RESOLVED_PENDING_CONFIRMATION):
        if g.status == target:
            continue
        check_transition(g, target, ctx.actor)
        before = _snapshot(g)
        g.status = target
        audit.record(
            db,
            ctx,
            "update_status" if target == Status.IN_PROGRESS else "auto_resolve",
            g.id,
            before=before,
            after={**_snapshot(g), "department_note": department_note},
        )
    notify_citizen(
        db,
        g,
        "WHATSAPP" if g.citizen_contact else "IN_APP",
        T.RESOLUTION_ASK[T.lang(g.language)].format(ref=g.ref_no),
        ctx,
    )
    db.commit()
    _call_back(db, g, "WORK_DONE")
    return g


@observe(name="confirm-resolution", as_type="tool", capture_input=False, capture_output=False)
def citizen_confirm(
    db: Session, g: Grievance, note: str | None, citizen_id: str | None
) -> Grievance:
    ctx = ActorContext(actor=Actor.CITIZEN, actor_id=citizen_id)
    if g.status == Status.CLOSED and not g.citizen_confirmed:
        # An officer already closed it; the citizen agrees. Recorded, nothing else changes.
        before = _snapshot(g)
        g.citizen_confirmed = True
        audit.record(
            db, ctx, "citizen_confirm", g.id, before=before, after={**_snapshot(g), "note": note}
        )
        db.commit()
        score(g.trace_id, "citizen-confirmed-resolution", 1, "BOOLEAN")
        return g
    if g.status != Status.RESOLVED_PENDING_CONFIRMATION:
        raise ValueError("Only a case marked resolved can be confirmed")
    before = _snapshot(g)
    g.citizen_confirmed = True
    auto = is_auto_resolvable(g)
    if not g.sensitive and not auto:
        # Sensitive cases stay open until a human officer closes them.
        check_transition(g, Status.CLOSED, Actor.CITIZEN)
        g.status = Status.CLOSED
    audit.record(
        db, ctx, "citizen_confirm", g.id, before=before, after={**_snapshot(g), "note": note}
    )
    if auto:
        # A routine case that the AI resolved is closed by the AI, but only now that the citizen
        # has confirmed. The backend guards still apply (see lifecycle.check_transition).
        ai = ActorContext(
            actor=Actor.AI_SYSTEM,
            model=AUTO_RESOLVE_MODEL,
            confidence=g.classification_confidence or 0.0,
            reasoning="The citizen confirmed the resolution and the Category Master allows "
            "auto-resolution for this category, so the case is closed.",
        )
        check_transition(g, Status.CLOSED, ai.actor)
        before = _snapshot(g)
        g.status = Status.CLOSED
        audit.record(db, ai, "auto_close", g.id, before=before, after=_snapshot(g))
        notify_citizen(
            db,
            g,
            "WHATSAPP" if g.citizen_contact else "IN_APP",
            T.CLOSED_AFTER_CONFIRM[T.lang(g.language)].format(ref=g.ref_no),
            ai,
        )
    db.commit()
    # Citizen feedback becomes a score on the trace that routed the case.
    score(g.trace_id, "citizen-confirmed-resolution", 1, "BOOLEAN")
    return g


@observe(name="dispute-resolution", as_type="tool", capture_input=False, capture_output=False)
def citizen_dispute(
    db: Session, g: Grievance, note: str | None, citizen_id: str | None
) -> Grievance:
    """A dispute reopens the case automatically and escalates it."""
    if g.status not in (Status.RESOLVED_PENDING_CONFIRMATION, Status.CLOSED):
        raise ValueError("Only a resolved or closed case can be disputed")
    ctx = ActorContext(actor=Actor.CITIZEN, actor_id=citizen_id)
    before = _snapshot(g)
    check_transition(g, Status.REOPENED, Actor.CITIZEN)
    g.status = Status.REOPENED
    g.citizen_confirmed = False
    audit.record(
        db, ctx, "citizen_dispute", g.id, before=before, after={**_snapshot(g), "note": note}
    )
    db.flush()
    score(g.trace_id, "citizen-confirmed-resolution", 0, "BOOLEAN")
    escalate(
        db,
        g,
        ActorContext(actor=Actor.SYSTEM_SCHEDULER, reasoning="Citizen disputed the resolution"),
        reason=f"Citizen disputed resolution: {note or 'no reason given'}",
        kind="DISPUTE",
    )
    return g


@observe(name="escalate-case", as_type="tool", capture_input=False, capture_output=False)
def escalate(
    db: Session,
    g: Grievance,
    ctx: ActorContext,
    reason: str,
    level: str = "SUPERVISOR",
    kind: str = "ESCALATION",
) -> Alert:
    before = _snapshot(g)
    g.escalated = True
    alert = Alert(
        grievance_id=g.id,
        incident_id=g.incident_id,
        kind=kind,
        level=level,
        message=f"{g.ref_no}: {reason}",
        raised_by=ctx.actor,
    )
    db.add(alert)
    audit.record(db, ctx, "escalate", g.id, before=before, after={**_snapshot(g), "reason": reason})
    coord = db.get(Department, "D020")  # District Grievance Coordination Cell
    for dept in {get_department(db, g.department_id), coord} - {None}:
        dispatch_webhook(
            db, dept, f"{kind}_RAISED", g, {"ref_no": g.ref_no, "reason": reason, "level": level}
        )
    db.commit()
    return alert


@observe(name="notify-citizen", as_type="tool", capture_input=False, capture_output=False)
def notify_citizen(
    db: Session, g: Grievance, channel: str, message: str, ctx: ActorContext
) -> NotificationOutbox:
    """Simulated notification: written to the outbox, never sent to a real contact."""
    note = NotificationOutbox(
        grievance_id=g.id, channel=channel, language=g.language, message=message
    )
    db.add(note)
    audit.record(db, ctx, "notify_citizen", g.id, after={"channel": channel, "message": message})
    db.commit()
    return note


@observe(name="dispatch-webhook", as_type="tool", capture_input=False, capture_output=False)
def dispatch_webhook(
    db: Session, dept: Department, event: str, g: Grievance | None, payload: dict
) -> WebhookEvent:
    """Log an outbound work order/escalation; also forward it to n8n when configured."""
    url = get_settings().n8n_webhook_url
    evt = WebhookEvent(
        direction="OUT",
        mock_webhook_id=dept.mock_webhook_id,
        event=event,
        grievance_id=g.id if g else None,
        payload={"department_id": dept.department_id, **payload},
        forwarded_to=url,
    )
    if url:
        try:
            resp = httpx.post(
                url,
                json={"event": event, "mock_webhook_id": dept.mock_webhook_id, **evt.payload},
                timeout=5,
            )
            evt.delivery_status = f"HTTP_{resp.status_code}"
        except httpx.HTTPError as exc:
            log.warning("n8n forward failed: %s", exc)
            evt.delivery_status = "FORWARD_FAILED"
    db.add(evt)
    annotate(
        input={"event": event, "mock_webhook_id": dept.mock_webhook_id, "forwarded": bool(url)},
        output={"delivery_status": evt.delivery_status},
    )
    return evt


@observe(name="set-priority", as_type="tool", capture_input=False, capture_output=False)
def set_priority(
    db: Session, g: Grievance, result, ctx: ActorContext, breach_risk: float | None = None
) -> Grievance:
    """Store the holistic priority score and its factors (never raw submission volume)."""
    before = {"priority": g.priority, "priority_score": g.priority_score}
    g.priority = result.label
    g.priority_score = result.score
    g.priority_factors = result.factors
    if breach_risk is not None:
        g.breach_risk = breach_risk
    audit.record(
        db,
        ctx,
        "set_priority",
        g.id,
        before=before,
        after={"priority": g.priority, "score": result.score, "factors": result.factors},
    )
    return g
