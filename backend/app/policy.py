"""Deterministic policy gate. Plain code, never an LLM.

The Category Master is the source of truth: its `sensitive`, `identity_hiding` and
`auto_resolution_allowed` flags are read at runtime, never hard-coded. Rules are evaluated in
the order below and the first match decides; the rule id is stored with the decision.

    P1  category is sensitive                       -> HUMAN_REVIEW
    P2  category is identity-hiding                 -> HUMAN_REVIEW (PII masked)
    P3  category forbids auto-resolution            -> HUMAN_REVIEW
    P6  safety signal on a non-sensitive category   -> HUMAN_REVIEW (case becomes sensitive)
    P4  classifier confidence below the threshold   -> HUMAN_REVIEW
    P5  top two categories too close to call        -> HUMAN_REVIEW
    P7  otherwise                                   -> AUTO_ROUTE

AUTO_ROUTE only lets the agent route and notify. Closing still needs the department's work
and the citizen's confirmation, and the backend guards in `lifecycle.py` back this up.
"""

from dataclasses import asdict, dataclass

from app.config import get_settings
from app.models import Category

HUMAN_REVIEW = "HUMAN_REVIEW"
AUTO_ROUTE = "AUTO_ROUTE"


@dataclass(frozen=True)
class PolicyDecision:
    decision: str
    rule_id: str
    reason: str
    # P6: the case is treated as sensitive even though its category is not.
    sensitive_override: bool = False
    mask_pii: bool = False

    @property
    def requires_human(self) -> bool:
        return self.decision == HUMAN_REVIEW

    def as_dict(self) -> dict:
        return asdict(self)


def evaluate(
    category: Category,
    confidence: float,
    margin: float | None = None,
    safety_signal: bool = False,
    threshold: float | None = None,
    ambiguity_margin: float | None = None,
) -> PolicyDecision:
    settings = get_settings()
    threshold = settings.confidence_threshold if threshold is None else threshold
    ambiguity_margin = settings.ambiguity_margin if ambiguity_margin is None else ambiguity_margin
    cid = f"{category.category_id} ({category.subcategory})"

    if category.sensitive:
        return PolicyDecision(
            HUMAN_REVIEW, "P1", f"{cid} is flagged sensitive in the Category Master", mask_pii=True
        )
    if category.identity_hiding:
        return PolicyDecision(
            HUMAN_REVIEW,
            "P2",
            f"{cid} is flagged identity-hiding in the Category Master",
            mask_pii=True,
        )
    if not category.auto_resolution_allowed:
        return PolicyDecision(
            HUMAN_REVIEW, "P3", f"{cid} does not allow auto-resolution in the Category Master"
        )
    if safety_signal:
        return PolicyDecision(
            HUMAN_REVIEW,
            "P6",
            f"Safety signal on {cid}: the text or similar past cases point to a sensitive "
            "issue, so a human must review it",
            sensitive_override=True,
            mask_pii=True,
        )
    if confidence < threshold:
        return PolicyDecision(
            HUMAN_REVIEW,
            "P4",
            f"Classification confidence {confidence:.2f} is below the {threshold:.2f} threshold",
        )
    if margin is not None and margin < ambiguity_margin:
        return PolicyDecision(
            HUMAN_REVIEW,
            "P5",
            f"Top two categories are too close (margin {margin:.2f} < {ambiguity_margin:.2f})",
        )
    return PolicyDecision(
        AUTO_ROUTE,
        "P7",
        f"{cid}: non-sensitive, auto-resolution allowed, confidence {confidence:.2f} "
        f">= {threshold:.2f}",
    )
