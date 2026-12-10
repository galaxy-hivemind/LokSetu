"""The LokSetu agent graphs (LangGraph).

Two graphs share the same retrieval and classification nodes:

  intake  : extract -> retrieve -> classify -> respond      (builds the draft the citizen confirms)
  submit  : retrieve -> classify -> decide -> file -> dedup -> prioritise -> notify
            (runs after the citizen confirms)

The submit graph recomputes retrieval and classification on the server, so a client can never
forge the confidence or category the policy gate relies on. The gate itself is plain code in
`app/policy.py`. Every node is traced; every write is audited as AI_SYSTEM with model,
confidence and reasoning.
"""

from __future__ import annotations

from collections import defaultdict
from functools import cache
from typing import TYPE_CHECKING, Any, TypedDict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import actions, dedup, policy, priority, sla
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
from app.config import get_settings
from app.models import Actor, Category, Department, Grievance, as_utc
from app.observability import (
    annotate,
    current_trace_id,
    observe,
    propagate,
    root_observe,
    score,
    trace_text,
    withhold_content,
)
from app.schemas import ActorContext, GrievanceCreate, GrievanceOut
from app.vector_search import Match, search_similar

if TYPE_CHECKING:  # importing it for real would pull LangChain in at server start
    from langchain_core.runnables import RunnableConfig

FALLBACK_CATEGORY = "C028"  # "Complaint routed to wrong department": used when nothing matches
# LokSetu's "problem not covered by any listed category" (see app/data/category_additions.csv).
UNLISTED_CATEGORY = "X007"
# A category that only nearly fits is never confident enough to skip a person (P4 in the gate).
UNSURE_FIT_CAP = 0.5
RULES_MODEL = "rules-knn-v1"


def _db(config: RunnableConfig) -> Session:
    return config["configurable"]["db"]


def _ids(matches: list[Match]) -> list[str]:
    return [m.case.grievance_id for m in matches]


def _traced_draft(draft: dict) -> dict:
    """The draft as it appears in traces: free text is withheld for sensitive complaints."""
    return {
        **draft,
        "description": trace_text(draft.get("description")),
        "summary": trace_text(draft.get("summary")),
    }


def _model_name() -> str:
    llm = get_llm()
    return getattr(llm, "last_model", None) or llm.name if llm else RULES_MODEL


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
    fit = "exact"
    if result and result.category_id in valid:
        top, conf = result.category_id, result.confidence
        runner = result.runner_up_category_id if result.runner_up_category_id in valid else None
        runner_conf = result.runner_up_confidence if runner else 0.0
        rationale, method, fit = result.rationale, llm.name, result.fit
        if fit != "exact":
            if fit == "none" and not valid[top].sensitive and UNLISTED_CATEGORY in valid:
                runner, runner_conf = top, conf
                top = UNLISTED_CATEGORY
            # Not a true match: never confident enough to route without a person.
            conf = min(conf, UNSURE_FIT_CAP)
            rationale = (
                f"{rationale} No listed category names this exact problem "
                f"({fit} fit), so an officer confirms the category."
            )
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
        added = None if pool is not matches else T.added_category(text)
        if added in valid:
            # Past cases only know the original categories; plain words name a newer one.
            runner, runner_conf = top, conf
            top, conf = added, min(conf, UNSURE_FIT_CAP)
            rationale = f"Offline keyword match for {valid[added].subcategory}. {rationale}"
        elif conf < get_settings().confidence_threshold:
            # A weak vote cannot tell whether the category really names this problem: say back
            # the citizen's own words, and the gate sends it to a person (confidence < threshold).
            fit = "partial"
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
        fit=fit,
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
    incident_id: int
    notification: str
    reply: str
    ready: bool


# ---------------------------------------------------------------- nodes


@observe(name="extract-complaint-draft", as_type="chain", capture_input=False, capture_output=False)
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
    if draft.locality.strip().lower() == (draft.taluka or "").strip().lower():
        draft.locality = ""  # the model repeated the taluka; keep only a real locality
    prev = state.get("prev_draft") or {}
    draft.taluka = draft.taluka or prev.get("taluka")
    draft.locality = draft.locality or prev.get("locality", "")
    if not draft.taluka and "taluka" not in draft.missing_details:
        draft.missing_details.append("taluka")
    if draft.taluka:
        draft.missing_details = [m for m in draft.missing_details if m != "taluka"]
    annotate(
        input={"text": trace_text(red), "language_hint": hint},
        output=_traced_draft(draft.model_dump()),
        metadata={"llm": _model_name(), "used_llm": out is not None},
    )
    return {"draft": draft.model_dump()}


@observe(
    name="retrieve-similar-cases", as_type="retriever", capture_input=False, capture_output=False
)
def retrieve_node(state: _State, config: RunnableConfig) -> dict:
    db = _db(config)
    draft = state.get("draft") or {}
    query = state["redacted_text"]
    if get_llm() and draft.get("description"):
        query = f"{draft['description']}\n{query}"
    matches = search_similar(db, query, k=5)
    annotate(
        input={"query": trace_text(query), "k": 5},
        output=[
            {"id": m.case.grievance_id, "cat": m.case.category_id, "sim": m.similarity}
            for m in matches
        ],
    )
    return {"matches": matches}


@observe(name="classify-category", as_type="chain", capture_input=False, capture_output=False)
def classify_node(state: _State, config: RunnableConfig) -> dict:
    s = _classify(_db(config), state["redacted_text"], state["matches"])
    annotate(
        input={"text": trace_text(state["redacted_text"]), "evidence_ids": _ids(state["matches"])},
        output=s.model_dump(),
    )
    update: dict[str, Any] = {"suggestion": s.model_dump()}
    if state.get("draft") is not None:
        update["draft"] = {**state["draft"], "category_id": s.category_id}
    return update


@observe(name="compose-reply", as_type="span", capture_input=False, capture_output=False)
def respond_node(state: _State, config: RunnableConfig) -> dict:
    draft = Draft(**state["draft"])
    sug = Suggestion(**state["suggestion"])
    lg = T.lang(draft.language)
    if not draft.taluka:
        reply = T.ASK_TALUKA[lg].format(examples=", ".join(T.TALUKAS[:4]))
        annotate(input={"missing": draft.missing_details}, output={"reply": reply, "ready": False})
        return {"reply": reply, "ready": False}
    place = ", ".join(p for p in (draft.locality, draft.taluka) if p)
    if sug.fit != "exact":
        # Say back what the citizen said, not the nearest label (which would be wrong).
        cat = _db(config).get(Category, sug.category_id)
        reply = T.CONFIRM_UNLISTED[lg].format(
            problem=(draft.summary or draft.description)[:160].rstrip(". "),
            dept=cat.responsible_department if cat else "",
            place=place,
            urgency=draft.urgency,
        )
    else:
        reply = T.CONFIRM[lg].format(
            category=f"{sug.category} / {sug.subcategory}", place=place, urgency=draft.urgency
        )
    annotate(input={"missing": draft.missing_details}, output={"reply": reply, "ready": True})
    return {"reply": reply, "ready": True}


@observe(name="apply-policy-gate", as_type="guardrail", capture_input=False, capture_output=False)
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


@observe(name="file-grievance", as_type="chain", capture_input=False, capture_output=False)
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
            channel=sub.get("channel", "web"),
            classification_confidence=conf,
            ctx=ctx,
        ),
    )
    actions.record_policy(
        db,
        g,
        decision,
        ctx,
        ai_summary=draft.summary,
        sentiment=draft.sentiment,
        evidence=[e.model_dump() for e in _evidence(state["matches"])],
        rationale=sug.rationale,
        model=sug.method,
    )
    actions.assign_department(db, g, ctx, force_human=decision.requires_human)
    annotate(
        input={
            "category_id": draft.category_id,
            "taluka": draft.taluka,
            "policy": decision.rule_id,
        },
        output={
            "ref_no": g.ref_no,
            "status": g.status,
            "department_id": g.department_id,
            "assignee": g.assignee,
        },
    )
    return {"grievance_id": g.id}


def _ctx(conf: float, reasoning: str, model: str | None = None) -> ActorContext:
    return ActorContext(
        actor=Actor.AI_SYSTEM, model=model or _model_name(), confidence=conf, reasoning=reasoning
    )


@observe(name="group-duplicates", as_type="chain", capture_input=False, capture_output=False)
def dedup_node(state: _State, config: RunnableConfig) -> dict:
    db = _db(config)
    g = db.get(Grievance, state["grievance_id"])
    conf = g.classification_confidence or 0.0
    ctx = _ctx(conf, "Duplicate check by meaning, place and time", "dedup-v1")
    incident = dedup.group_grievance(db, g, ctx)
    annotate(
        input={"ref_no": g.ref_no, "category_id": g.category_id, "taluka": g.taluka},
        output={
            "incident_id": incident.id if incident else None,
            "grouped_with": [m.ref_no for m in incident.grievances if m.id != g.id]
            if incident
            else [],
        },
    )
    if incident is None:
        return {}
    members = incident.grievances
    for m in members:
        others = len(members) - 1
        lg = T.lang(m.language)
        actions.notify_citizen(
            db,
            m,
            "WHATSAPP" if m.citizen_contact else "IN_APP",
            T.GROUPED[lg].format(ref=m.ref_no, n=others),
            _ctx(1.0, "Template update: grievance grouped into an incident", "template"),
        )
    return {"incident_id": incident.id}


@observe(name="score-priority", as_type="chain", capture_input=False, capture_output=False)
def priority_node(state: _State, config: RunnableConfig) -> dict:
    db = _db(config)
    g = db.get(Grievance, state["grievance_id"])
    cat = db.get(Category, g.category_id)
    members = g.incident.grievances if g.incident else [g]
    citizens = dedup.distinct_citizens(g.incident) if g.incident else 1
    risk = sla.initial_risk(db, g)
    for m in members:  # the incident grew, so everyone's affected-population factor changes
        res = priority.score_priority(m, cat, citizens)
        reasoning = (
            f"Priority {res.score:.0f}/100 = severity {res.factors['severity']} + urgency "
            f"{res.factors['urgency']} + affected population {res.factors['affected_population']} "
            f"+ vulnerability {res.factors['vulnerability']}. Estimated SLA breach risk "
            f"{risk.risk:.0%}: {risk.basis}."
        )
        ctx = _ctx(m.classification_confidence or 0.0, reasoning, "priority-score-v1")
        actions.set_priority(db, m, res, ctx, breach_risk=risk.risk if m.id == g.id else None)
    db.commit()
    annotate(
        input={"ref_no": g.ref_no, "distinct_citizens_in_incident": citizens},
        output={
            "score": g.priority_score,
            "priority": g.priority,
            "factors": g.priority_factors,
            "breach_risk": risk.risk,
            "risk_basis": risk.basis,
        },
    )
    return {}


@observe(
    name="send-registration-update", as_type="chain", capture_input=False, capture_output=False
)
def notify_node(state: _State, config: RunnableConfig) -> dict:
    db = _db(config)
    g = db.get(Grievance, state["grievance_id"])
    dept = db.get(Department, g.department_id)
    lg = T.lang(g.language)
    due = as_utc(g.sla_due_at).strftime("%d %b %Y")
    extra = T.HUMAN_EXTRA[lg] if g.policy_decision == policy.HUMAN_REVIEW else ""
    message = T.REGISTERED[lg].format(
        ref=g.ref_no, dept=dept.department_name, date=due, extra=extra
    ) + T.CODE_NOTE[lg].format(code=g.access_code)
    ctx = ActorContext(
        actor=Actor.AI_SYSTEM,
        model=_model_name(),
        confidence=1.0,
        reasoning="Template status update sent after routing; no AI-generated claims.",
    )
    channel = "WHATSAPP" if g.citizen_contact else "IN_APP"
    actions.notify_citizen(db, g, channel, message, ctx)
    annotate(
        input={"ref_no": g.ref_no, "channel": channel, "language": g.language},
        output={"message": message},
    )
    return {"notification": message}


@cache  # built on first use: LangGraph takes about a second to import
def _build_intake():
    from langgraph.graph import END, START, StateGraph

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


@cache
def _build_submit():
    from langgraph.graph import END, START, StateGraph

    g = StateGraph(_State)
    for name, fn in [
        ("retrieve", retrieve_node),
        ("classify", classify_node),
        ("decide", decide_node),
        ("file", file_node),
        ("dedup", dedup_node),
        ("prioritise", priority_node),
        ("notify", notify_node),
    ]:
        g.add_node(name, fn)
    g.add_edge(START, "retrieve")
    g.add_edge("retrieve", "classify")
    g.add_edge("classify", "decide")
    g.add_edge("decide", "file")
    g.add_edge("file", "dedup")
    g.add_edge("dedup", "prioritise")
    g.add_edge("prioritise", "notify")
    g.add_edge("notify", END)
    return g.compile()


# ---------------------------------------------------------------- entry points


@root_observe(name="intake-complaint", as_type="agent", capture_input=False, capture_output=False)
def run_intake(db: Session, body: IntakeIn) -> IntakeOut:
    """One conversation turn. All turns of a conversation share `session_id`."""
    user_text = "\n".join(m.text for m in body.messages if m.role == "user")
    redacted = T.redact_pii(user_text)
    with (
        withhold_content(T.safety_signal(user_text)),
        propagate(
            session_id=body.session_id,
            tags=["intake"],
            metadata={"channel": body.channel, "language_hint": body.language_hint or "none"},
        ),
    ):
        # Trace input/output is what a reviewer needs at a glance: the citizen's message in,
        # the agent's reply out.
        annotate(input=trace_text(redacted))
        state = _build_intake().invoke(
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
        annotate(
            output=out.reply,
            metadata={
                "language": out.draft.language,
                "taluka": out.draft.taluka or "unknown",
                "suggested_category": out.suggestion.category_id,
                "confidence": out.suggestion.confidence,
                "ready_for_confirmation": out.ready_for_confirmation,
                "model": out.llm,
            },
        )
    return out


@root_observe(name="submit-grievance", as_type="agent", capture_input=False, capture_output=False)
def run_submit(db: Session, body: SubmitIn) -> SubmitOut:
    if not body.citizen_confirmed:
        raise ValueError("The citizen must confirm the draft before it is submitted")
    if not body.draft.taluka:
        raise ValueError("A taluka is required")
    redacted = T.redact_pii(body.original_text)
    chosen = db.get(Category, body.draft.category_id) if body.draft.category_id else None
    sensitive_text = T.safety_signal(body.original_text) or bool(chosen and chosen.sensitive)
    with (
        withhold_content(sensitive_text),
        propagate(
            session_id=body.session_id,
            tags=["submit"],
            metadata={"language": body.draft.language, "taluka": body.draft.taluka},
        ),
    ):
        annotate(input=trace_text(redacted))
        state = _build_submit().invoke(
            {
                "user_text": body.original_text,
                "redacted_text": redacted,
                "submit": body.model_dump(mode="json"),
            },
            config={"configurable": {"db": db}},
        )
        g = db.get(Grievance, state["grievance_id"])
        decision = policy.PolicyDecision(**state["decision"])
        sug = Suggestion(**state["suggestion"])
        out = SubmitOut(
            grievance=GrievanceOut.model_validate(g),
            access_code=g.access_code or "",
            policy=PolicyOut(**decision.as_dict()),
            suggestion=sug,
            evidence=_evidence(state["matches"]),
            notification=state["notification"],
            llm=_model_name(),
            trace_id=current_trace_id(),
        )
        annotate(
            output={
                "ref_no": g.ref_no,
                "status": g.status,
                "decision": decision.decision,
                "policy_rule": decision.rule_id,
                "reason": decision.reason,
                "department_id": g.department_id,
                "priority": g.priority,
                "incident_id": g.incident_id,
            },
            metadata={
                "category_id": g.category_id,
                "confidence": g.classification_confidence,
                "sensitive": g.sensitive,
                "model": out.llm,
                "evidence_ids": _ids(state["matches"]),
            },
        )
        # Scores make routing quality filterable and chartable in Langfuse.
        score(
            out.trace_id,
            "policy-auto-routed",
            float(not decision.requires_human),
            "BOOLEAN",
            comment=f"{decision.rule_id}: {decision.reason}",
        )
        score(out.trace_id, "classification-confidence", float(g.classification_confidence or 0))
        score(out.trace_id, "sensitive-case", float(g.sensitive), "BOOLEAN")
    return out
