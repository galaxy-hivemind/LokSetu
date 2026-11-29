"""Grievance status machine and the non-negotiable safety guards.

These guards run in the backend, so they hold no matter what an agent or a prompt asks for:
- The AI can never close a sensitive case, or any case whose category forbids auto-resolution.
- The AI can never close a case the citizen has not confirmed.
- The AI can never reject a grievance. A human can, but must give a reason.
"""

from app.models import Actor, Grievance, Status

S = Status

TRANSITIONS: dict[Status, set[Status]] = {
    S.SUBMITTED: {S.ROUTED, S.HUMAN_REVIEW, S.REJECTED},
    S.ROUTED: {S.IN_PROGRESS, S.HUMAN_REVIEW},
    S.HUMAN_REVIEW: {S.ROUTED, S.IN_PROGRESS, S.CLOSED, S.REJECTED},
    S.IN_PROGRESS: {S.RESOLVED_PENDING_CONFIRMATION, S.HUMAN_REVIEW, S.CLOSED},
    S.RESOLVED_PENDING_CONFIRMATION: {S.CLOSED, S.REOPENED, S.IN_PROGRESS},
    S.REOPENED: {S.ROUTED, S.IN_PROGRESS, S.HUMAN_REVIEW},
    S.CLOSED: {S.REOPENED},
    S.REJECTED: {S.REOPENED},
}


class TransitionError(ValueError):
    """Invalid state change."""


class PolicyViolation(PermissionError):
    """A change that the responsible-AI rules forbid for this actor."""


def check_transition(g: Grievance, target: Status, actor: Actor, note: str | None = None) -> None:
    current = Status(g.status)
    if target not in TRANSITIONS[current]:
        raise TransitionError(f"Cannot move {g.ref_no} from {current} to {target}")

    if target == S.REJECTED:
        if actor == Actor.AI_SYSTEM:
            raise PolicyViolation("RULE_01: the AI must never reject a grievance")
        if not note:
            raise PolicyViolation("A human rejection must include a reason")

    if target == S.CLOSED and actor == Actor.AI_SYSTEM:
        if g.sensitive:
            raise PolicyViolation(
                "RULE_SENSITIVE: sensitive cases must never be auto-closed; "
                "a human officer must close it"
            )
        if not g.auto_resolution_allowed:
            raise PolicyViolation("Category Master forbids auto-resolution for this category")
        if not g.citizen_confirmed:
            raise PolicyViolation(
                "The AI can close a case only after the citizen confirms the resolution"
            )

    if target == S.CLOSED and actor == Actor.CITIZEN and g.sensitive:
        raise PolicyViolation("Sensitive cases are closed by a human officer after review")

    if target == S.CLOSED and current == S.IN_PROGRESS and actor != Actor.HUMAN_OFFICER:
        raise TransitionError("Only an officer can close a case that has not been marked resolved")
