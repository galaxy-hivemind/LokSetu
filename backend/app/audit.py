"""Audit trail. Every write goes through `record()` so reviewers can see who did what.

AI actions must carry the mandatory HackFusion audit format:
    { actor: "AI_SYSTEM", model, confidence, timestamp, reasoning }
"""

from sqlalchemy.orm import Session

from app.models import Actor, AuditLog
from app.observability import annotate, current_trace_id
from app.schemas import ActorContext


class AuditError(ValueError):
    pass


def validate_actor(ctx: ActorContext) -> None:
    if ctx.actor == Actor.AI_SYSTEM:
        missing = [f for f in ("model", "confidence", "reasoning") if getattr(ctx, f) in (None, "")]
        if missing:
            raise AuditError(f"AI_SYSTEM actions must include {', '.join(missing)}")


def record(
    db: Session,
    ctx: ActorContext,
    action: str,
    grievance_id: int | None = None,
    before: dict | None = None,
    after: dict | None = None,
    policy_rule: str | None = None,
) -> AuditLog:
    validate_actor(ctx)
    entry = AuditLog(
        grievance_id=grievance_id,
        actor=ctx.actor,
        actor_id=ctx.actor_id,
        action=action,
        model=ctx.model,
        confidence=ctx.confidence,
        reasoning=ctx.reasoning,
        policy_rule=policy_rule or ctx.policy_rule,
        before=before,
        after=after,
        trace_id=current_trace_id(),
    )
    db.add(entry)
    annotate(
        input={"action": action, "grievance_id": grievance_id, "before": before},
        output={"after": after},
        metadata={
            "actor": str(ctx.actor),
            "model": ctx.model,
            "confidence": ctx.confidence,
            "reasoning": ctx.reasoning,
            "policy_rule": entry.policy_rule,
        },
    )
    return entry
