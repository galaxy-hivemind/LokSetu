"""A full-looking district for judging: a few hundred complaints over the last month.

    python -m app.demo_bulk              add 240 cases (does nothing if they are already there)
    python -m app.demo_bulk --count 400  add a different number
    python -m app.demo_bulk --remove     delete only the cases this script added

Every case is marked with a `demo-bulk-` contact and the model name `demo-bulk-seed`, so none of it
can be mistaken for a real complaint, and removing it never touches anything else. Rows are written
in one transaction, without calling the LLM, the embedder or any webhook.
"""

import argparse
import random
import sys
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import policy, priority, sla
from app.agents.text import TALUKAS
from app.auth import new_access_code
from app.db import SessionLocal, init_db
from app.models import (
    Actor,
    Alert,
    AuditLog,
    Category,
    Department,
    Grievance,
    NotificationOutbox,
    Status,
    utcnow,
)

MARK = "demo-bulk-"
MODEL = "demo-bulk-seed"

# category id -> what a citizen would say. {p} is the place.
TEXTS = {
    "C001": "A large pothole near {p} is damaging vehicles and two-wheelers keep skidding.",
    "C002": "The footpath near {p} is broken and elderly people cannot walk on it.",
    "C003": "A water pipeline has been leaking near {p} and the street is flooded.",
    "C004": "Water supply near {p} has been irregular for a week.",
    "C005": "Tap water near {p} is muddy and smells bad.",
    "C006": "Garbage has not been collected near {p} for three days.",
    "C007": "People are dumping waste in the open near {p}.",
    "C008": "The drain near {p} is blocked and dirty water is overflowing on the road.",
    "C009": "The streetlight near {p} has not worked for several nights.",
    "C010": "A live wire is hanging low near {p}.",
    "C011": "The health centre near {p} has no drinking water or seating for patients.",
    "C012": "The public toilet near {p} is in an unsafe, unclean condition.",
    "C013": "My income certificate from the office near {p} is still pending.",
    "C014": "The land record for our plot near {p} has the wrong survey number.",
    "C015": "The gram panchayat office near {p} has not acted on our application.",
    "C016": "The park near {p} has broken benches and overgrown grass.",
    "C019": "My welfare scheme application filed at {p} has had no reply.",
    "C020": "The government school near {p} has a leaking classroom roof.",
    "C021": "The bus shelter near {p} has a damaged roof and no seating.",
    "C022": "Farmers near {p} are waiting for an agriculture officer visit.",
    "C023": "The irrigation canal near {p} is choked and fields are not getting water.",
    "C024": "No veterinary doctor has visited {p} although cattle are sick.",
    "C025": "The ration shop near {p} is giving less grain than the entitled quantity.",
    "C026": "A group has been threatening residents near {p} in the evenings.",
    "C027": "Rainwater has flooded houses near {p} after last night's storm.",
    "C029": "We have reported the same problem near {p} many times and nothing has changed.",
    "X001": "There has been no electricity in houses near {p} since yesterday.",
    "X002": "Voltage near {p} is very low and the transformer keeps failing.",
    "X003": "The electricity bill for our house near {p} is far higher than the meter shows.",
    "X004": "The hand pump near {p} has stopped working.",
    "X005": "Stray dogs near {p} are chasing children going to school.",
    "X006": "Stagnant water near {p} is breeding mosquitoes and several people have fever.",
    # Sensitive categories, kept general on purpose.
    "C017": "A woman near {p} reports repeated harassment and asks for help.",
    "C018": "There is a child protection concern near {p} that needs an officer.",
    "C030": "I was refused a medical service near {p} and want it looked at privately.",
}
SPOTS = [
    "the main bus stand",
    "the old market",
    "Shivaji Chowk",
    "the Zilla Parishad school",
    "the temple road",
    "Ambedkar Nagar",
    "the railway crossing",
    "the weekly bazaar",
    "Gandhi Nagar",
    "the primary health centre",
]
NAMES = [
    "Asha",
    "Vikas",
    "Sunita",
    "Rahul",
    "Meena",
    "Imran",
    "Kavita",
    "Sachin",
    "Pooja",
    "Anil",
]
SURNAMES = ["Jadhav", "Shinde", "Kulkarni", "Shaikh", "Pawar", "Kamble", "More", "Deshmukh"]
RESOLVED_NOTE = "Field visit done and the work completed."
OPEN = {str(s) for s in sla.OPEN_STATUSES}


def _pick_state(rng: random.Random, needs_human: bool) -> str:
    waiting = Status.HUMAN_REVIEW if needs_human else Status.ROUTED
    return rng.choices(
        [
            waiting,
            Status.IN_PROGRESS,
            Status.RESOLVED_PENDING_CONFIRMATION,
            Status.CLOSED,
            Status.REOPENED,
        ],
        weights=[30, 22, 10, 34, 4],
    )[0]


def _age(rng: random.Random, status: str, sla_days: int) -> float:
    """Days since filing. Most open cases are inside their deadline; a few are near or past it."""
    if status not in OPEN:
        return rng.uniform(0.5, 28)
    roll = rng.random()
    if roll < 0.07:
        return sla_days * rng.uniform(1.05, 1.8)  # late
    if roll < 0.17:
        return sla_days * rng.uniform(0.6, 0.95)  # at risk
    return sla_days * rng.uniform(0.02, 0.45)


def existing(db: Session) -> int:
    return db.scalar(
        select(func.count())
        .select_from(Grievance)
        .where(Grievance.citizen_contact.like(f"{MARK}%"))
    )


def seed(db: Session, count: int = 240, rng_seed: int = 7) -> int:
    if existing(db):
        return 0
    rng = random.Random(rng_seed)
    cats = {c.category_id: c for c in db.scalars(select(Category)) if c.category_id in TEXTS}
    if not cats:
        raise RuntimeError("No categories yet. Run `python -m app.seed --users` first.")
    depts = {d.department_id: d for d in db.scalars(select(Department))}
    model = sla.SlaModel(db)
    now = utcnow()
    year = now.year

    # Every category once, then everyday problems far more often than sensitive ones.
    ids = sorted(cats)
    weights = [2 if cats[i].sensitive else 6 for i in ids]
    chosen = (ids + rng.choices(ids, weights=weights, k=max(0, count - len(ids))))[:count]
    rng.shuffle(chosen)

    first = (db.scalar(select(func.max(Grievance.id))) or 0) + 1
    plans = []
    for n, cid in enumerate(chosen):
        cat = cats[cid]
        dept = depts[cat.responsible_department_id]
        # Nanded city gets the most complaints, as a district headquarters would.
        areas = [t for t in TALUKAS if t in (dept.jurisdiction_talukas or TALUKAS)]
        taluka = rng.choices(areas, weights=[6 if t == "Nanded" else 1 for t in areas])[0]
        locality = rng.choice(SPOTS)
        decision = policy.evaluate(cat, 0.93, 0.9)
        status = str(_pick_state(rng, decision.requires_human))
        age = _age(rng, status, cat.sla_days)
        created = now - timedelta(days=age)
        text = TEXTS[cid].format(p=f"{locality}, {taluka}")
        g = Grievance(
            ref_no=f"LS-{year}-{first + n:06d}",
            access_code=new_access_code(),
            channel=rng.choices(["web", "phone"], weights=[3, 1])[0],
            citizen_name=f"{rng.choice(NAMES)} {rng.choice(SURNAMES)} (demo)",
            citizen_contact=f"{MARK}{n:04d}",
            language="en",
            original_text=text,
            description=text,
            taluka=taluka,
            locality=locality,
            urgency=rng.choices(["LOW", "MEDIUM", "HIGH"], weights=[2, 5, 3])[0],
            category_id=cid,
            department_id=dept.department_id,
            assignee=cat.default_assignee,
            sensitive=cat.sensitive,
            identity_hiding=cat.identity_hiding,
            auto_resolution_allowed=cat.auto_resolution_allowed,
            priority=cat.default_priority,
            classification_confidence=0.93,
            classification_model=MODEL,
            classification_rationale=f"Seeded under category {cid}.",
            policy_decision=decision.decision,
            policy_rule=decision.rule_id,
            ai_summary=text,
            sentiment="neutral",
            status=status,
            citizen_confirmed=status == Status.CLOSED,
            escalated=False,
            created_at=created,
            sla_due_at=created + timedelta(days=cat.sla_days),
        )
        score = priority.score_priority(g, cat)
        g.priority, g.priority_score, g.priority_factors = score.label, score.score, score.factors
        # How long ago the last thing happened, never before filing.
        g.updated_at = created + timedelta(days=age * rng.uniform(0.3, 0.9))
        if status in OPEN:
            g.breach_risk = model.risk(cid, cat.sla_days, age, taluka).risk
        plans.append((g, decision, dept, age))

    db.add_all([p[0] for p in plans])
    db.flush()  # assigns ids

    for g, decision, dept, age in plans:
        _history(db, g, decision, dept)
        _alert(db, g, age, now)
    db.commit()
    return len(plans)


def _history(db: Session, g: Grievance, decision, dept: Department) -> None:
    """The audit trail and the citizen message a case in this state would have."""

    def log(action: str, at, actor=Actor.AI_SYSTEM, after=None, reason=None):
        ai = actor == Actor.AI_SYSTEM
        db.add(
            AuditLog(
                grievance_id=g.id,
                actor=actor,
                actor_id=None if ai else f"officer.{g.department_id.lower()}",
                action=action,
                model=MODEL if ai else None,
                confidence=0.93 if ai else None,
                reasoning=f"Demo data: {reason}" if reason else "Demo data",
                policy_rule=decision.rule_id if action == "policy_decision" else None,
                after=after,
                timestamp=at,
            )
        )

    start = g.created_at
    step = (g.updated_at - start) / 3
    first = str(Status.HUMAN_REVIEW if decision.requires_human else Status.ROUTED)
    log("create_grievance", start, after={"status": str(Status.SUBMITTED)})
    log("policy_decision", start, after=decision.as_dict(), reason=decision.reason)
    log(
        "assign_department",
        start,
        after={"status": first, "department_id": dept.department_id},
    )
    if g.status not in (Status.ROUTED, Status.HUMAN_REVIEW):
        officer = Actor.HUMAN_OFFICER
        log("update_status", start + step, officer, {"status": str(Status.IN_PROGRESS)})
        if g.status != Status.IN_PROGRESS:
            done = str(Status.RESOLVED_PENDING_CONFIRMATION)
            log("update_status", start + step * 2, officer, {"status": done}, RESOLVED_NOTE)
        if g.status == Status.CLOSED:
            log("citizen_confirm", g.updated_at, Actor.CITIZEN, {"status": str(Status.CLOSED)})
        if g.status == Status.REOPENED:
            log("citizen_dispute", g.updated_at, Actor.CITIZEN, {"status": str(Status.REOPENED)})
    db.add(
        NotificationOutbox(
            grievance_id=g.id,
            channel="WHATSAPP",
            message=f"Your complaint {g.ref_no} is registered with {dept.department_name}.",
            created_at=start,
        )
    )


def _alert(db: Session, g: Grievance, age: float, now) -> None:
    """Raise the same alerts the deadline scan would, so the button does not raise them all at once.

    About half are already acknowledged, which keeps "Needs attention" readable.
    """
    if g.status not in OPEN:
        return
    total = (g.sla_due_at - g.created_at).total_seconds() / 86400
    if age > total:
        kind, level, head = "SLA_BREACHED", "DISTRICT", "SLA breached"
    elif age / total >= 0.5 and (g.breach_risk or 0) >= 0.7:
        kind, level, head = "SLA_RISK", "SUPERVISOR", "SLA breach likely"
    else:
        return
    g.escalated = True
    db.add(
        Alert(
            grievance_id=g.id,
            kind=kind,
            level=level,
            message=(
                f"{g.ref_no}: {head}: {age:.1f} of {total:g} SLA days used. Statistical estimate "
                "from synthetic history, not a verified fact."
            ),
            raised_by=str(Actor.SYSTEM_SCHEDULER),
            acknowledged=g.id % 3 == 0,
            created_at=now - timedelta(hours=g.id % 40),
        )
    )


def remove(db: Session) -> int:
    ids = list(
        db.scalars(select(Grievance.id).where(Grievance.citizen_contact.like(f"{MARK}%")))
    )
    if ids:
        for model in (Alert, AuditLog, NotificationOutbox):
            db.execute(delete(model).where(model.grievance_id.in_(ids)))
        db.execute(delete(Grievance).where(Grievance.id.in_(ids)))
        db.commit()
    return len(ids)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--count", type=int, default=240)
    parser.add_argument("--remove", action="store_true", help="delete the cases this script added")
    args = parser.parse_args()
    init_db()
    with SessionLocal() as db:
        if args.remove:
            print(f"Removed {remove(db)} demo cases.")
            return 0
        added = seed(db, args.count)
        print(f"Added {added} demo cases." if added else "Demo cases are already there.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
