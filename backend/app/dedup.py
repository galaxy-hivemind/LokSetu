"""Duplicate detection and grouping into incidents.

A grievance joins an incident when a recent open grievance in the same category and taluka is
close enough on a weighted score of meaning, place and time:

    score = 0.6 * semantic similarity + 0.25 * location + 0.15 * time

Grouping never merges or drops anything: every grievance keeps its own reference number,
status history and notifications. The incident is only a link between them.
"""

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, undefer

from app import audit
from app.agents import text as T
from app.config import get_settings
from app.embeddings import get_embedder
from app.models import Grievance, Incident, Status, as_utc
from app.observability import annotate, observe
from app.schemas import ActorContext

W_SEMANTIC, W_LOCATION, W_TIME = 0.6, 0.25, 0.15
CLOSED = {Status.CLOSED, Status.REJECTED}


@dataclass
class DuplicateMatch:
    grievance: Grievance
    score: float
    semantic: float
    location: float
    time: float


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _location_score(a: Grievance, b: Grievance) -> float:
    if a.taluka != b.taluka:
        return 0.0
    if a.locality and b.locality and a.locality.strip().lower() == b.locality.strip().lower():
        return 1.0
    return 0.5


def grievance_text(g: Grievance) -> str:
    return T.redact_pii(f"{g.description}\n{g.original_text}")


def embed_grievance(g: Grievance) -> list[float]:
    embedder = get_embedder()
    g.embedding = embedder.embed_documents([grievance_text(g)])[0]
    g.embedding_model = embedder.name
    return g.embedding


def find_duplicates(db: Session, g: Grievance) -> list[DuplicateMatch]:
    s = get_settings()
    if g.embedding is None:
        embed_grievance(g)
    window = timedelta(days=s.dedup_window_days)
    created = as_utc(g.created_at)
    rows = db.scalars(
        select(Grievance)
        .options(undefer(Grievance.embedding))
        .where(
            Grievance.id != g.id,
            Grievance.category_id == g.category_id,
            Grievance.taluka == g.taluka,
            Grievance.status.not_in([str(x) for x in CLOSED]),
            Grievance.embedding.is_not(None),
            Grievance.embedding_model == g.embedding_model,
        )
    ).all()
    out = []
    for other in rows:
        gap = abs(created - as_utc(other.created_at))
        if gap > window:
            continue
        sem = max(0.0, _cos(g.embedding, other.embedding))
        loc = _location_score(g, other)
        tm = max(0.0, 1.0 - gap / window)
        score = W_SEMANTIC * sem + W_LOCATION * loc + W_TIME * tm
        if score >= s.dedup_threshold:
            out.append(DuplicateMatch(other, round(score, 3), round(sem, 3), loc, round(tm, 3)))
    return sorted(out, key=lambda m: m.score, reverse=True)


@observe(name="link-duplicates", as_type="tool", capture_input=False, capture_output=False)
def group_grievance(db: Session, g: Grievance, ctx: ActorContext) -> Incident | None:
    """Link `g` with its duplicates into one incident. Returns the incident, or None."""
    matches = find_duplicates(db, g)
    annotate(
        input={"ref_no": g.ref_no},
        output=[{"ref": m.grievance.ref_no, "score": m.score} for m in matches],
    )
    if not matches:
        db.commit()
        return None

    best = matches[0]
    incident = best.grievance.incident or Incident(
        category_id=g.category_id,
        taluka=g.taluka,
        locality=g.locality or best.grievance.locality,
        summary=(g.description or g.original_text)[:200],
    )
    if incident.id is None:
        db.add(incident)
        db.flush()

    newly_linked = [g] + [m.grievance for m in matches if m.grievance.incident_id is None]
    for member in newly_linked:
        if member.incident_id == incident.id:
            continue
        member.incident_id = incident.id
        why = (
            f"Grouped with {best.grievance.ref_no}: score {best.score} "
            f"(semantic {best.semantic}, location {best.location}, time {best.time})"
            if member is g
            else f"Linked to incident {incident.id} because of new report {g.ref_no}"
        )
        audit.record(
            db,
            ctx.model_copy(update={"reasoning": why}),
            "link_to_incident",
            member.id,
            after={"incident_id": incident.id},
        )
    db.commit()
    return incident


def distinct_citizens(incident: Incident) -> int:
    """People affected, not submissions: the same contact filing twice counts once."""
    keys = {(m.citizen_contact or m.citizen_name or f"anon-{m.id}") for m in incident.grievances}
    return len(keys)
