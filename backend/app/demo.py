"""Demo data and a rehearsal runner for the HackFusion video.

    python -m app.demo seed            a believable district: aged cases, a primed duplicate group,
                                        a case about to breach its deadline, one awaiting the citizen
    python -m app.demo reset --yes     delete ALL cases, alerts, audit, messages (keeps users and data)
    python -m app.demo run             play the three mandatory scenarios against a running server

The seed is deterministic and offline apart from embeddings (Gemini when a key is set, otherwise the
hash fallback). It never calls the LLM, so it works when the model is rate limited. Everything it
creates is recorded in the audit trail under the AI_SYSTEM actor with the model name `demo-seed`,
and every demo citizen contact starts with `demo-`, so nothing is mistaken for real data.
"""

import argparse
import os
import sys
from datetime import timedelta

if __name__ == "__main__":  # keep the command line quiet: do not trace seed data to Langfuse
    os.environ["LANGFUSE_PUBLIC_KEY"] = ""
    os.environ["LANGFUSE_SECRET_KEY"] = ""

from sqlalchemy import delete, select, update  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import actions, dedup, policy, priority, sla  # noqa: E402
from app.agents import text as T  # noqa: E402
from app.agents.graph import _evidence  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402
from app.models import (  # noqa: E402
    Actor,
    Alert,
    AuditLog,
    CallSession,
    Category,
    Grievance,
    Incident,
    NotificationOutbox,
    OutboundCall,
    Status,
    WebhookEvent,
    as_utc,
)
from app.schemas import ActorContext, GrievanceCreate  # noqa: E402

DEMO_MARK = "demo-"
MODEL = "demo-seed"


def _ai(reason: str, confidence: float = 0.95) -> ActorContext:
    return ActorContext(
        actor=Actor.AI_SYSTEM, model=MODEL, confidence=confidence, reasoning=f"Demo seed: {reason}"
    )


def _officer(username: str) -> ActorContext:
    return ActorContext(actor=Actor.HUMAN_OFFICER, actor_id=username)


# The backdrop. `age` is how many days ago the complaint was filed; `steps` are officer actions.
# Deadlines are the Category Master's own (C003 3 days, C008 2 days, ...).
CASES = [
    {
        "key": "near_breach",
        "category": "C003",
        "taluka": "Kandhar",
        "locality": "Temple Road",
        "text": "Water pipeline is leaking continuously near Temple Road in Kandhar and the road is flooded.",
        "contact": "demo-9000000001",
        "name": "Demo citizen A",
        "age": 1.8,
        "urgency": "HIGH",
        "note": "60% of the 3-day deadline used: the proactive check raises an alert",
    },
    {
        "key": "drain_1",
        "category": "C008",
        "taluka": "Mudkhed",
        "locality": "Shivaji Nagar",
        "text": "Drain is blocked near Shivaji Nagar in Mudkhed and dirty water is overflowing on the road.",
        "contact": "demo-9000000002",
        "name": "Demo citizen B",
        "age": 0.8,
        "urgency": "HIGH",
        "note": "first of the primed duplicate group",
    },
    {
        "key": "drain_2",
        "category": "C008",
        "taluka": "Mudkhed",
        "locality": "Shivaji Nagar",
        "text": "The drain near Shivaji Nagar in Mudkhed is blocked, dirty water is overflowing onto the road.",
        "contact": "demo-9000000003",
        "name": "Demo citizen C",
        "age": 0.3,
        "urgency": "HIGH",
        "note": "second of the primed duplicate group: a live report joins it as the third",
        "group": True,
    },
    {
        "key": "in_progress",
        "category": "C001",
        "taluka": "Hadgaon",
        "locality": "Old Market",
        "text": "Large pothole near Old Market in Hadgaon is damaging vehicles, please repair it.",
        "contact": "demo-9000000004",
        "name": "Demo citizen D",
        "age": 1.5,
        "urgency": "MEDIUM",
        "steps": [("officer.d001", Status.IN_PROGRESS)],
        "note": "an officer has started work",
    },
    {
        "key": "awaiting_citizen",
        "category": "C006",
        "taluka": "Biloli",
        "locality": "Main Chowk",
        "text": "Garbage has not been collected at Main Chowk in Biloli for three days.",
        "contact": "demo-9000000005",
        "name": "Demo citizen E",
        "age": 1.2,
        "urgency": "MEDIUM",
        "steps": [
            ("officer.d003", Status.IN_PROGRESS),
            ("officer.d003", Status.RESOLVED_PENDING_CONFIRMATION),
        ],
        "note": "marked solved: use its access code to demonstrate confirm and dispute",
    },
    {
        "key": "sensitive",
        "category": "C026",
        "taluka": "Nanded",
        "locality": "Vazirabad",
        "text": "A threat to public safety has been reported near the Vazirabad bus depot, please route for immediate review.",
        "contact": "demo-9000000006",
        "name": "Demo citizen F",
        "age": 0.4,
        "urgency": "CRITICAL",
        "note": "sensitive: stays with a person, identity hidden",
    },
    {
        "key": "certificate",
        "category": "C013",
        "taluka": "Umri",
        "locality": "Umri Town",
        "text": "My income certificate application at the tehsil office in Umri has been pending for a month.",
        "contact": "demo-9000000007",
        "name": "Demo citizen G",
        "age": 4.0,
        "urgency": "LOW",
        "note": "a slow, routine case",
    },
    {
        "key": "bus_stop",
        "category": "C021",
        "taluka": "Bhokar",
        "locality": "Bhokar Town",
        "text": "The bus shelter near Bhokar Town has a damaged roof and no seating.",
        "contact": "demo-9000000008",
        "name": "Demo citizen H",
        "age": 0.2,
        "urgency": "MEDIUM",
        "note": "fresh and routine",
    },
]

REGISTERED = "Your complaint {ref} is registered. Access code {code}."


def _shift(db: Session, g: Grievance, days: float) -> None:
    """Move a complaint and everything recorded about it back in time, consistently."""
    delta = timedelta(days=days)
    g.created_at = as_utc(g.created_at) - delta
    g.sla_due_at = as_utc(g.sla_due_at) - delta
    for model, col in (
        (AuditLog, "timestamp"),
        (NotificationOutbox, "created_at"),
        (WebhookEvent, "created_at"),
    ):
        for row in db.scalars(select(model).where(model.grievance_id == g.id)):
            setattr(row, col, as_utc(getattr(row, col)) - delta)


def _prioritise(db: Session, g: Grievance, cat: Category) -> None:
    members = g.incident.grievances if g.incident else [g]
    citizens = dedup.distinct_citizens(g.incident) if g.incident else 1
    risk = sla.initial_risk(db, g)
    for m in members:
        res = priority.score_priority(m, cat, citizens)
        ctx = _ai(f"priority {res.score:.0f}/100; breach risk {risk.risk:.0%}")
        actions.set_priority(db, m, res, ctx, breach_risk=risk.risk if m.id == g.id else None)
    db.commit()


def _file(db: Session, spec: dict) -> Grievance:
    cat = db.get(Category, spec["category"])
    conf = 0.95
    g = actions.create_grievance(
        db,
        GrievanceCreate(
            original_text=spec["text"],
            description=spec["text"],
            language="en",
            category_id=spec["category"],
            taluka=spec["taluka"],
            locality=spec["locality"],
            urgency=spec["urgency"],
            citizen_name=spec["name"],
            citizen_contact=spec["contact"],
            citizen_confirmed_draft=True,
            classification_confidence=conf,
            ctx=_ai(f"filed on the citizen's behalf ({spec['note']})"),
        ),
    )
    decision = policy.evaluate(cat, conf, 0.9, safety_signal=T.safety_signal(spec["text"]))
    evidence = None
    try:  # similar past cases make the case file realistic; skip quietly if embeddings are down
        from app.vector_search import search_similar

        evidence = [e.model_dump() for e in _evidence(search_similar(db, spec["text"], k=5))]
    except Exception:  # noqa: BLE001 - the seed must not fail on an optional extra
        evidence = None
    ctx = _ai(f"{decision.rule_id}: {decision.reason}", conf)
    actions.record_policy(
        db,
        g,
        decision,
        ctx,
        ai_summary=spec["text"][:140],
        sentiment="neutral",
        evidence=evidence,
        rationale=f"Seeded under category {spec['category']}.",
        model=MODEL,
    )
    actions.assign_department(db, g, ctx, force_human=decision.requires_human)
    if spec.get("group") or spec["key"] == "drain_1":
        dedup.group_grievance(db, g, _ai("duplicate check by meaning, place and time"))
        if g.incident:
            for m in g.incident.grievances:
                actions.notify_citizen(
                    db,
                    m,
                    "WHATSAPP",
                    T.GROUPED["en"].format(ref=m.ref_no, n=len(g.incident.grievances) - 1),
                    _ai("grouped into an incident"),
                )
    _prioritise(db, g, cat)
    actions.notify_citizen(
        db,
        g,
        "WHATSAPP",
        REGISTERED.format(ref=g.ref_no, code=g.access_code),
        _ai("registration update", 1.0),
    )
    for username, status in spec.get("steps", []):
        actions.update_status(db, g, status, _officer(username), note="Demo seed")
    return g


def is_seeded(db: Session) -> bool:
    return (
        db.scalar(
            select(Grievance.id).where(Grievance.citizen_contact.like(f"{DEMO_MARK}%")).limit(1)
        )
        is not None
    )


def seed(db: Session) -> dict:
    """Create the backdrop. Returns the references and access codes the presenter needs."""
    if is_seeded(db):
        raise RuntimeError(
            "Demo data is already there. Run `python -m app.demo reset --yes` first."
        )
    made: dict[str, Grievance] = {}
    for spec in CASES:
        made[spec["key"]] = _file(db, spec)
    # Age everything last so the audit trail stays in order and the two drain reports stay inside the window.
    for spec in CASES:
        g = made[spec["key"]]
        _shift(db, g, spec["age"])
        g.breach_risk = sla.initial_risk(db, g).risk
    db.commit()
    return {
        key: {
            "ref_no": g.ref_no,
            "access_code": g.access_code,
            "status": g.status,
            "department": g.department_id,
        }
        for key, g in made.items()
    }


def reset(db: Session) -> dict:
    if get_settings().environment == "production":
        raise RuntimeError("Refusing to delete case data in production")
    counts = {}
    for name, model in (
        ("webhook_events", WebhookEvent),
        ("notifications", NotificationOutbox),
        ("alerts", Alert),
        ("audit_entries", AuditLog),
        # Phone calls point at complaints (and complaint numbers restart after a reset).
        ("outbound_calls", OutboundCall),
        ("call_sessions", CallSession),
    ):
        counts[name] = db.execute(delete(model)).rowcount
    db.execute(update(Grievance).values(incident_id=None))
    counts["grievances"] = db.execute(delete(Grievance)).rowcount
    counts["incidents"] = db.execute(delete(Incident)).rowcount
    db.commit()
    return counts


# ---------------------------------------------------------------- rehearsal over HTTP

SCENARIO_TEXT = {
    "routine": "आमच्या अर्धापूर मध्ये मुख्य रस्त्यावर मोठा खड्डा पडला आहे, गाड्यांचे नुकसान होत आहे",
    "sensitive": "हमारे लोहा के बस स्टैंड पर रोज शाम को कुछ लड़के औरतों को छेड़ते हैं",
    "duplicate": "Drain is blocked near Shivaji Nagar in Mudkhed and dirty water is overflowing on the road.",
}


class Rehearsal:
    def __init__(self, api: str, password: str):
        import httpx

        self.http = httpx.Client(base_url=api.rstrip("/"), timeout=120)
        self.password = password
        self.failures = 0

    def check(self, ok: bool, label: str, detail: str = "") -> None:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}{(' - ' + detail) if detail else ''}")
        self.failures += 0 if ok else 1

    def login(self, username: str) -> dict:
        r = self.http.post("/auth/login", json={"username": username, "password": self.password})
        r.raise_for_status()
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    def file(
        self, text: str, session: str, locality: str | None = None, taluka: str | None = None
    ) -> dict:
        r = self.http.post(
            "/agent/intake",
            json={"messages": [{"role": "user", "text": text}], "session_id": session},
        )
        r.raise_for_status()
        draft = r.json()["draft"]
        if locality:
            draft["locality"] = locality
        if taluka:
            draft["taluka"] = taluka
        r = self.http.post(
            "/agent/submit",
            json={
                "draft": draft,
                "original_text": text,
                "citizen_confirmed": True,
                "session_id": session,
                "citizen_name": "Demo rehearsal",
                "citizen_contact": "demo-rehearsal",
            },
        )
        r.raise_for_status()
        return r.json()

    def run(self) -> int:
        print("\nScenario 1: a routine complaint, handled automatically")
        out = self.file(SCENARIO_TEXT["routine"], "demo-rehearsal-1")
        g, code = out["grievance"], out["access_code"]
        print(f"  filed {g['ref_no']} (code {code}), model {out['llm']}")
        self.check(
            out["policy"]["rule_id"] == "P7", "auto-routed by rule P7", out["policy"]["rule_id"]
        )
        self.check(g["status"] == "ROUTED", "routed to the department", g["status"])
        officer = self.login("officer.d001")
        for status in ("IN_PROGRESS", "RESOLVED_PENDING_CONFIRMATION"):
            r = self.http.post(
                f"/grievances/{g['ref_no']}/status", json={"status": status}, headers=officer
            )
            self.check(r.status_code == 200, f"officer moves it to {status}")
        r = self.http.post(f"/grievances/{g['ref_no']}/confirm", json={"code": code})
        self.check(
            r.status_code == 200 and r.json()["status"] == "CLOSED", "citizen confirms, case closes"
        )

        print("\nScenario 2: a sensitive complaint stays with a person")
        out = self.file(SCENARIO_TEXT["sensitive"], "demo-rehearsal-2")
        g = out["grievance"]
        print(f"  filed {g['ref_no']} (code {out['access_code']}), model {out['llm']}")
        self.check(
            out["policy"]["decision"] == "HUMAN_REVIEW",
            "kept for a human",
            out["policy"]["rule_id"],
        )
        self.check(
            g["sensitive"] is True and g["status"] == "HUMAN_REVIEW",
            "marked sensitive, in human review",
        )
        agent = self.login("ai-agent")
        ai = {
            "actor": "AI_SYSTEM",
            "model": "rehearsal",
            "confidence": 0.99,
            "reasoning": "rehearsal: try to close",
        }
        r = self.http.post(
            f"/grievances/{g['ref_no']}/status", json={"status": "CLOSED", "ctx": ai}, headers=agent
        )
        self.check(
            r.status_code in (403, 422),
            "the AI is refused when it tries to close it",
            f"HTTP {r.status_code}",
        )
        wrong = self.http.get(f"/grievances/{g['ref_no']}", headers=officer)
        self.check(
            wrong.status_code == 403,
            "an officer from another department cannot open it",
            f"HTTP {wrong.status_code}",
        )

        print("\nScenario 3: duplicates are grouped, a deadline warning arrives early")
        out = self.file(
            SCENARIO_TEXT["duplicate"],
            "demo-rehearsal-3",
            locality="Shivaji Nagar",
            taluka="Mudkhed",
        )
        g = out["grievance"]
        print(f"  filed {g['ref_no']} (code {out['access_code']})")
        self.check(
            g["incident_id"] is not None, "grouped into an incident", f"incident {g['incident_id']}"
        )
        sup = self.login("supervisor")
        case = self.http.get(f"/grievances/{g['ref_no']}/case", headers=sup).json()
        refs = [m["ref_no"] for m in case["incident_members"]]
        self.check(len(refs) >= 2, "each report keeps its own reference number", ", ".join(refs))
        scan = self.http.post("/alerts/scan", headers=sup).json()
        alerts = self.http.get("/alerts", headers=sup).json()
        risk = [a for a in alerts if a["kind"] == "SLA_RISK"]
        self.check(
            bool(risk),
            "a deadline warning was raised before any breach",
            f"{len(risk)} open; scan {scan}",
        )

        print(
            f"\n{'All checks passed.' if not self.failures else str(self.failures) + ' check(s) failed.'}"
        )
        return 1 if self.failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed", help="create the demo backdrop")
    rs = sub.add_parser("reset", help="delete all case data")
    rs.add_argument("--yes", action="store_true", help="confirm that you want everything deleted")
    rn = sub.add_parser("run", help="play the three scenarios against a running API")
    rn.add_argument("--api", default="http://localhost:8000")
    args = parser.parse_args()

    if args.cmd == "run":
        return Rehearsal(args.api, get_settings().demo_password).run()

    init_db()
    with SessionLocal() as db:
        if args.cmd == "reset":
            if not args.yes:
                print(
                    "This deletes ALL grievances, alerts, audit entries and messages. Add --yes to go ahead."
                )
                return 1
            print("Deleted:", reset(db))
            return 0
        try:
            made = seed(db)
        except RuntimeError as exc:
            print(exc)
            return 1
    print("Demo data created:\n")
    for key, v in made.items():
        print(
            f"  {key:<17} {v['ref_no']}  {v['status']:<30} {v['department']}  code {v['access_code']}"
        )
    print(
        "\nNext: open docs/DEMO.md for the video script. The citizen dispute demo uses 'awaiting_citizen'."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
