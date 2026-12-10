import pytest
from sqlalchemy import select

from app import demo_bulk, sla
from app.config import get_settings
from app.db import SessionLocal
from app.models import Grievance


def test_bulk_demo_fills_the_district_and_removes_cleanly(client):
    with SessionLocal() as db:
        demo_bulk.remove(db)
        before = len(list(db.scalars(select(Grievance.id))))
        assert demo_bulk.seed(db, 120) == 120
        assert demo_bulk.seed(db, 120) == 0  # safe to run twice

        rows = list(
            db.scalars(select(Grievance).where(Grievance.citizen_contact.like("demo-bulk-%")))
        )
        assert len({g.department_id for g in rows}) >= 18
        assert len({g.taluka for g in rows}) >= 12
        assert len({g.status for g in rows}) >= 5
        # the deadline scan has nothing left to raise for these
        assert not [a for a in sla.scan_sla(db).alerts if a.grievance_id in {g.id for g in rows}]

        assert demo_bulk.remove(db) == 120
        assert len(list(db.scalars(select(Grievance.id)))) == before


@pytest.mark.parametrize(("demo_sign_in", "shown"), [(True, "••••••10"), (False, "+919876543210")])
def test_phone_numbers_are_masked_while_anyone_can_sign_in(
    client, make_grievance, monkeypatch, demo_sign_in, shown
):
    monkeypatch.setattr(get_settings(), "demo_sign_in", demo_sign_in)
    g = make_grievance(citizen_contact="+919876543210")
    r = client.get(f"/grievances/{g['ref_no']}", headers={"X-Role": "supervisor"})
    assert r.json()["citizen_contact"] == shown
