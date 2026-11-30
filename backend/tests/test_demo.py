"""The demo seed must produce exactly the situations the video script relies on."""

import pytest
from sqlalchemy import select

from app import demo, sla
from app.config import get_settings
from app.db import SessionLocal
from app.models import Alert, AuditLog, Grievance, Incident, NotificationOutbox, as_utc, utcnow


@pytest.fixture(scope="module")
def seeded(client):
    """Start from an empty case table, then seed once for the module."""
    with SessionLocal() as db:
        demo.reset(db)
        made = demo.seed(db)
    return made


def load(ref):
    with SessionLocal() as db:
        return db.scalar(select(Grievance).where(Grievance.ref_no == ref))


def test_seed_creates_the_backdrop(seeded):
    assert set(seeded) == {c["key"] for c in demo.CASES}
    with SessionLocal() as db:
        rows = db.scalars(select(Grievance)).all()
    assert len(rows) == len(demo.CASES)
    assert all((g.citizen_contact or "").startswith("demo-") for g in rows)


def test_cases_are_aged_so_the_story_works(seeded):
    now = utcnow()
    near = load(seeded["near_breach"]["ref_no"])
    used = (now - as_utc(near.created_at)).total_seconds() / (
        as_utc(near.sla_due_at) - as_utc(near.created_at)
    ).total_seconds()
    assert 0.5 < used < 0.75  # past half of the 3-day deadline, not yet breached
    fresh = load(seeded["bus_stop"]["ref_no"])
    assert (now - as_utc(fresh.created_at)).total_seconds() < 0.5 * 86400


def test_audit_history_moves_with_the_case(seeded):
    g = load(seeded["near_breach"]["ref_no"])
    with SessionLocal() as db:
        stamps = [
            as_utc(a.timestamp)
            for a in db.scalars(select(AuditLog).where(AuditLog.grievance_id == g.id))
        ]
    assert (
        stamps and max(stamps) < utcnow() - (utcnow() - as_utc(g.created_at)) * 0.5
    )  # all in the past, not "now"


def test_duplicate_group_is_primed_with_separate_references(seeded):
    one, two = load(seeded["drain_1"]["ref_no"]), load(seeded["drain_2"]["ref_no"])
    assert one.incident_id is not None and one.incident_id == two.incident_id
    assert one.ref_no != two.ref_no and one.access_code != two.access_code
    with SessionLocal() as db:
        assert len(db.get(Incident, one.incident_id).grievances) == 2
        grouped = db.scalars(
            select(NotificationOutbox).where(NotificationOutbox.message.contains("linked with"))
        ).all()
    assert {n.grievance_id for n in grouped} >= {one.id, two.id}


def test_a_live_third_report_joins_the_primed_group(seeded, client):
    from tests.test_agent_flow import intake, submit

    text = demo.SCENARIO_TEXT["duplicate"]
    draft = intake(client, text)["draft"]
    draft["locality"], draft["taluka"] = "Shivaji Nagar", "Mudkhed"
    out = submit(client, text, draft, citizen_contact="demo-live").json()
    assert out["grievance"]["incident_id"] == load(seeded["drain_1"]["ref_no"]).incident_id


def test_sensitive_backdrop_case_is_held_for_a_person(seeded):
    g = load(seeded["sensitive"]["ref_no"])
    assert g.sensitive and g.status == "HUMAN_REVIEW" and g.policy_rule == "P1"


def test_a_case_awaits_the_citizen_and_can_be_disputed(seeded, anon):
    s = seeded["awaiting_citizen"]
    assert s["status"] == "RESOLVED_PENDING_CONFIRMATION" and len(s["access_code"]) == 6
    r = anon.post(
        f"/grievances/{s['ref_no']}/dispute",
        json={"code": s["access_code"], "note": "Still not collected"},
    )
    assert r.status_code == 200 and r.json()["status"] == "REOPENED"


def test_the_proactive_check_warns_before_the_breach(seeded, client):
    near = load(seeded["near_breach"]["ref_no"])
    r = client.post("/alerts/scan")  # as supervisor via the test client
    assert r.status_code == 200
    with SessionLocal() as db:
        kinds = [a.kind for a in db.scalars(select(Alert).where(Alert.grievance_id == near.id))]
    assert "SLA_RISK" in kinds and "SLA_BREACHED" not in kinds
    assert sla.initial_risk  # sanity: the module is the one the scan uses


def test_seeding_twice_is_refused(seeded):
    with SessionLocal() as db, pytest.raises(RuntimeError, match="already there"):
        demo.seed(db)


def test_reset_clears_cases_and_keeps_accounts(seeded):
    with SessionLocal() as db:
        from app.models import User

        users_before = len(db.scalars(select(User)).all())
        counts = demo.reset(db)
        assert counts["grievances"] >= len(demo.CASES)
        assert db.scalars(select(Grievance)).all() == []
        assert db.scalars(select(Alert)).all() == []
        assert len(db.scalars(select(User)).all()) == users_before
        demo.seed(db)  # leave the module's data in place for later tests


def test_reset_is_refused_in_production(monkeypatch):
    monkeypatch.setattr(get_settings(), "environment", "production")
    with SessionLocal() as db, pytest.raises(RuntimeError, match="production"):
        demo.reset(db)
