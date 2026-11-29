"""The LokSetu agent graphs (LangGraph).

Two graphs share the same retrieval and classification nodes:

  intake  : extract -> retrieve -> classify -> respond      (builds the draft the citizen confirms)
  submit  : retrieve -> classify -> decide -> file -> notify (runs after the citizen confirms)

The submit graph recomputes retrieval and classification on the server, so a client can never
forge the confidence or category the policy gate relies on. The gate itself is plain code in
`app/policy.py`. Every node is traced; every write is audited as AI_SYSTEM with model,
confidence and reasoning.
"""

from collections import defaultdict
from datetime import UTC
from typing import Any, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import actions, policy
from app.agents import text as T
from app.agents.llm import get_llm
from app.agents.schemas import (
    Draft,
    Evidence,
    IntakeIn,
    IntakeOut,
    PolicyOut,
    SubmitIn,
    SubmitOut,
    Suggestion,
)
from app.models import Actor, Category, Department, Grievance
from app.observability import annotate, current_trace_id, observe
from app.schemas import ActorContext, GrievanceCreate, GrievanceOut
from app.vector_search import Match, search_similar

FALLBACK_CATEGORY = "C028"  # "Complaint routed to wrong department": used when nothing matches
RULES_MODEL = "rules-knn-v1"


def _db(config: RunnableConfig) -> Session:
    return config["configurable"]["db"]


def _model_name() -> str:
    llm = get_llm()
    return llm.name if llm else RULES_MODEL


# ---------------------------------------------------------------- shared helpers


def _evidence(matches: list[Match]) -> list[Evidence]:
    return [
        Evidence(
            grievance_id=m.case.grievance_id,
            similarity=m.similarity,
            category_id=m.case.category_id,
            subcategory=m.case.subcategory,
            taluka=m.case.taluka,
            complaint_text=m.case.complaint_text,
            resolution_text=m.case.resolution_text,
            resolution_days=m.case.resolution_days,
            citizen_feedback=m.case.citizen_feedback,
        )
        for m in matches
    ]


def _knn_vote(matches: list[Match]) -> tuple[str, float, str | None, float, str]:
    """Weighted vote of the retrieved cases. Confidence also drops when matches are weak."""
    if not matches:
        return FALLBACK_CATEGORY, 0.0, None, 0.0, "No similar past cases were found."
    scores: dict[str, float] = defaultdict(float)
    for m in matches:
        scores[m.case.category_id] += max(m.similarity, 0.0)
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    total = sum(scores.values()) or 1.0
    strength = min(1.0, max(m.similarity for m in matches) / 0.5)
    top_id, top_score = ranked[0]
    runner = ranked[1] if len(ranked) > 1 else (None, 0.0)
    votes = sum(1 for m in matches if m.case.category_id == top_id)
    rationale = f"{votes} of {len(matches)} similar past cases were filed under {top_id}."
    return (
        top_id,
        round(top_score / total * strength, 3),
        runner[0],
        round(runner[1] / total * strength, 3),
        rationale,
    )


def _classify(db: Session, text: str, matches: list[Match]) -> Suggestion:
    llm = get_llm()
    valid = {c.category_id: c for c in db.scalars(select(Category))}
    result = None
    if llm:
        result = llm.classify(
            text, list(valid.values()), [e.model_dump() for e in _evidence(matches)]
        )
    if result and result.category_id in valid:
        top, conf = result.category_id, result.confidence
        runner = result.runner_up_category_id if result.runner_up_category_id in valid else None
        runner_conf = result.runner_up_confidence if runner else 0.0
        rationale, method = result.rationale, llm.name
    else:
        # Offline fallback. If the text carries a safety signal, vote among sensitive cases only,
        # so a harassment complaint is not filed under a routine category.
        pool = matches
        if T.safety_signal(text) and any(m.case.sensitive for m in matches):
            pool = [m for m in matches if m.case.sensitive]
        top, conf, runner, runner_conf, rationale = _knn_vote(pool)
        if top not in valid:
            top = FALLBACK_CATEGORY
        method = "knn-evidence"
    cat = valid[top]
    return Suggestion(
        category_id=top,
        category=cat.category,
        subcategory=cat.subcategory,
        confidence=round(conf, 3),
        runner_up_category_id=runner,
        runner_up_confidence=round(runner_conf, 3),
        rationale=rationale,
        method=method,
    )


class _State(TypedDict, total=False):
    # inputs
    user_text: str
    redacted_text: str
    language_hint: str | None
    prev_draft: dict | None
    submit: dict
    # working
    draft: dict
    matches: list[Match]
    suggestion: dict
    decision: dict
    grievance_id: int
    notification: str
    reply: str
    ready: bool


# ---------------------------------------------------------------- nodes


@observe(name="agent.intake.extract", capture_input=False, capture_output=False)
def extract_node(state: _State, config: RunnableConfig) -> dict:
    text, red = state["user_text"], state["redacted_text"]
    hint = state.get("language_hint")
    out = get_llm().extract_draft(red, hint) if get_llm() else None
    if out:
        taluka = out.taluka if out.taluka in T.TALUKAS else T.find_taluka(text)
        draft = Draft(
            language=out.language,
            description=out.description,
            taluka=taluka,
            locality=out.locality or "",
            urgency=out.urgency,
            missing_details=list(out.missing_details),
            summary=out.summary,
            sentiment=out.sentiment,
        )
    else:
        draft = Draft(
            language=T.detect_language(text, hint),
            description=red[:500],
            taluka=T.find_taluka(text),
            urgency=T.guess_urgency(text),
            summary=red[:140],
        )
    prev = state.get("prev_draft") or {}
    draft.taluka = draft.taluka or prev.get("taluka")
    draft.locality = draft.locality or prev.get("locality", "")
    if not draft.taluka and "taluka" not in draft.missing_details:
        draft.missing_details.append("taluka")
    if draft.taluka:
        draft.missing_details = [m for m in draft.missing_details if m != "taluka"]
    annotate(output=draft.model_dump(), metadata={"llm": _model_name()})
    return {"draft": draft.model_dump()}


@observe(name="agent.rag.retrieve", capture_input=False, capture_output=False)
def retrieve_node(state: _State, config: RunnableConfig) -> dict:
    db = _db(config)
    draft = state.get("draft") or {}
    query = state["redacted_text"]
    if get_llm() and draft.get("description"):
        query = f"{draft['description']}\n{query}"
    matches = search_similar(db, query, k=5)
    annotate(
        input={"query": query},
        output=[
            {"id": m.case.grievance_id, "cat": m.case.category_id, "sim": m.similarity}
            for m in matches
        ],
    )
    return {"matches": matches}


@observe(name="agent.classify", capture_input=False, capture_output=False)
def classify_node(state: _State, config: RunnableConfig) -> dict:
    s = _classify(_db(config), state["redacted_text"], state["matches"])
    annotate(output=s.model_dump())
    update: dict[str, Any] = {"suggestion": s.model_dump()}
    if state.get("draft") is not None:
        update["draft"] = {**state["draft"], "category_id": s.category_id}
    return update


@observe(name="agent.intake.respond", capture_input=False, capture_output=False)
def respond_node(state: _State, config: RunnableConfig) -> dict:
    draft = Draft(**state["draft"])
    sug = Suggestion(**state["suggestion"])
    lg = T.lang(draft.language)
    if not draft.taluka:
        reply = T.ASK_TALUKA[lg].format(examples=", ".join(T.TALUKAS[:4]))
        return {"reply": reply, "ready": False}
    place = ", ".join(p for p in (draft.locality, draft.taluka) if p)
    reply = T.CONFIRM[lg].format(
        category=f"{sug.category} / {sug.subcategory}", place=place, urgency=draft.urgency
    )
    return {"reply": reply, "ready": True}


@observe(name="agent.policy.decide", capture_input=False, capture_output=False)
def decide_node(state: _State, config: RunnableConfig) -> dict:
    db = _db(config)
    sub = state["submit"]
    draft = Draft(**sub["draft"])
    sug = Suggestion(**state["suggestion"])
    matches: list[Match] = state["matches"]

    chosen_id = (
        draft.category_id
        if draft.category_id and db.get(Category, draft.category_id)
        else sug.category_id
    )
    cat = db.get(Category, chosen_id)
    if chosen_id == sug.category_id:
        conf, margin = sug.confidence, sug.confidence - sug.runner_up_confidence
    elif chosen_id == sug.runner_up_category_id:
        conf, margin = sug.runner_up_confidence, None
    else:
        conf, margin = 0.0, None  # the citizen's choice has no support from the classifier

    top = db.get(Category, sug.category_id)
    signal = (
        T.safety_signal(f"{sub['original_text']} {draft.description or ''}")
        or (chosen_id != sug.category_id and bool(top and top.sensitive))
        or sum(1 for m in matches if m.case.sensitive) >= 3
    )
    decision = policy.evaluate(cat, conf, margin, safety_signal=signal)
    annotate(
        input={
            "category": chosen_id,
            "confidence": conf,
            "margin": margin,
            "safety_signal": signal,
        },
        output=decision.as_dict(),
    )
    return {
        "decision": decision.as_dict(),
        "draft": {**draft.model_dump(), "category_id": chosen_id},
    }


@observe(name="agent.action.file", capture_input=False, capture_output=False)
def file_node(state: _State, config: RunnableConfig) -> dict:
    db = _db(config)
    sub = state["submit"]
    draft = Draft(**state["draft"])
    sug = Suggestion(**state["suggestion"])
    decision = policy.PolicyDecision(**state["decision"])
    conf = sug.confidence if draft.category_id == sug.category_id else 0.0
    reasoning = (
        f"{sug.rationale} Policy {decision.rule_id}: {decision.reason}. "
        f"Decision: {decision.decision}."
    )
    ctx = ActorContext(
        actor=Actor.AI_SYSTEM,
        model=_model_name(),
        confidence=conf,
        reasoning=reasoning,
        policy_rule=decision.rule_id,
    )
    g = actions.create_grievance(
        db,
        GrievanceCreate(
            original_text=sub["original_text"],
            transcript=sub.get("transcript"),
            description=draft.description,
            language=draft.language,
            category_id=draft.category_id,
            taluka=draft.taluka,
            locality=draft.locality,
            urgency=draft.urgency,
            citizen_name=sub.get("citizen_name"),
            citizen_contact=sub.get("citizen_contact"),
            citizen_confirmed_draft=True,
            classification_confidence=conf,
            ctx=ctx,
        ),
    )
    actions.record_policy(db, g, decision, ctx, ai_summary=draft.summary, sentiment=draft.sentiment)
    actions.assign_department(db, g, ctx, force_human=decision.requires_human)
    return {"grievance_id": g.id}


@observe(name="agent.action.notify", capture_input=False, capture_output=False)
def notify_node(state: _State, config: RunnableConfig) -> dict:
    db = _db(config)
    g = db.get(Grievance, state["grievance_id"])
    dept = db.get(Department, g.department_id)
    lg = T.lang(g.language)
    due = g.sla_due_at.astimezone(UTC).strftime("%d %b %Y")
    extra = T.HUMAN_EXTRA[lg] if g.policy_decision == policy.HUMAN_REVIEW else ""
    message = T.REGISTERED[lg].format(
        ref=g.ref_no, dept=dept.department_name, date=due, extra=extra
    )
    ctx = ActorContext(
        actor=Actor.AI_SYSTEM,
        model=_model_name(),
        confidence=1.0,
        reasoning="Template status update sent after routing; no AI-generated claims.",
    )
    channel = "WHATSAPP" if g.citizen_contact else "IN_APP"
    actions.notify_citizen(db, g, channel, message, ctx)
    return {"notification": message}


def _build_intake():
    g = StateGraph(_State)
    for name, fn in [
        ("extract", extract_node),
        ("retrieve", retrieve_node),
        ("classify", classify_node),
        ("respond", respond_node),
    ]:
        g.add_node(name, fn)
    g.add_edge(START, "extract")
    g.add_edge("extract", "retrieve")
    g.add_edge("retrieve", "classify")
    g.add_edge("classify", "respond")
    g.add_edge("respond", END)
    return g.compile()


def _build_submit():
    g = StateGraph(_State)
    for name, fn in [
        ("retrieve", retrieve_node),
        ("classify", classify_node),
        ("decide", decide_node),
        ("file", file_node),
        ("notify", notify_node),
    ]:
        g.add_node(name, fn)
    g.add_edge(START, "retrieve")
    g.add_edge("retrieve", "classify")
    g.add_edge("classify", "decide")
    g.add_edge("decide", "file")
    g.add_edge("file", "notify")
    g.add_edge("notify", END)
    return g.compile()


INTAKE_GRAPH = _build_intake()
SUBMIT_GRAPH = _build_submit()


# ---------------------------------------------------------------- entry points


@observe(name="agent.intake", capture_input=False, capture_output=False)
def run_intake(db: Session, body: IntakeIn) -> IntakeOut:
    user_text = "\n".join(m.text for m in body.messages if m.role == "user")
    redacted = T.redact_pii(user_text)
    annotate(input={"text": redacted}, metadata={"language_hint": body.language_hint})
    state = INTAKE_GRAPH.invoke(
        {
            "user_text": user_text,
            "redacted_text": redacted,
            "language_hint": body.language_hint,
            "prev_draft": body.draft.model_dump() if body.draft else None,
        },
        config={"configurable": {"db": db}},
    )
    out = IntakeOut(
        reply=state["reply"],
        draft=Draft(**state["draft"]),
        ready_for_confirmation=state["ready"],
        suggestion=Suggestion(**state["suggestion"]),
        evidence=_evidence(state["matches"]),
        llm=_model_name(),
        trace_id=current_trace_id(),
    )
    annotate(output={"reply": out.reply, "draft": out.draft.model_dump()})
    return out


@observe(name="agent.submit", capture_input=False, capture_output=False)
def run_submit(db: Session, body: SubmitIn) -> SubmitOut:
    if not body.citizen_confirmed:
        raise ValueError("The citizen must confirm the draft before it is submitted")
    if not body.draft.taluka:
        raise ValueError("A taluka is required")
    redacted = T.redact_pii(body.original_text)
    annotate(input={"text": redacted, "category": body.draft.category_id})
    state = SUBMIT_GRAPH.invoke(
        {
            "user_text": body.original_text,
            "redacted_text": redacted,
            "submit": body.model_dump(mode="json"),
        },
        config={"configurable": {"db": db}},
    )
    g = db.get(Grievance, state["grievance_id"])
    decision = policy.PolicyDecision(**state["decision"])
    out = SubmitOut(
        grievance=GrievanceOut.model_validate(g),
        policy=PolicyOut(**decision.as_dict()),
        suggestion=Suggestion(**state["suggestion"]),
        evidence=_evidence(state["matches"]),
        notification=state["notification"],
        llm=_model_name(),
        trace_id=current_trace_id(),
    )
    annotate(output={"ref_no": g.ref_no, "policy": decision.as_dict(), "status": g.status})
    return out
