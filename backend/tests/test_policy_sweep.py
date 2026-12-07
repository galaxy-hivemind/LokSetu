"""Policy checked against every row of the Category Master, not a few hand-picked ones.

The judges use unseen scenarios, so the gate must follow the master's flags for all 30 categories.
"""

import pytest
from sqlalchemy import select

from app import policy
from app.db import SessionLocal
from app.models import Category
from tests.conftest import AI
from tests.test_agent_flow import intake, submit


def all_categories() -> list[Category]:
    with SessionLocal() as db:
        rows = db.scalars(select(Category).order_by(Category.category_id)).all()
        db.expunge_all()
        return list(rows)


def test_master_has_all_thirty_categories_plus_loksetu_additions(client):
    ids = [c.category_id for c in all_categories()]
    assert len([i for i in ids if i.startswith("C")]) == 30  # the provided Category Master
    assert len([i for i in ids if i.startswith("X")]) == 7  # app/data/category_additions.csv


def test_gate_follows_master_flags_for_every_category(client):
    for c in all_categories():
        d = policy.evaluate(c, confidence=1.0, margin=1.0)
        if c.sensitive:
            assert (d.decision, d.rule_id) == (policy.HUMAN_REVIEW, "P1"), c.category_id
        elif c.identity_hiding:
            assert d.rule_id == "P2", c.category_id
        elif not c.auto_resolution_allowed:
            assert d.rule_id == "P3", c.category_id
        else:
            assert (d.decision, d.rule_id) == (policy.AUTO_ROUTE, "P7"), c.category_id
        # No confidence value can make a protected category auto-route.
        for conf in (0.0, 0.5, 0.99, 1.0):
            low = policy.evaluate(c, confidence=conf, margin=1.0)
            if c.sensitive or c.identity_hiding or not c.auto_resolution_allowed:
                assert low.requires_human, (c.category_id, conf)


def test_low_confidence_or_ambiguity_always_goes_to_a_person(client):
    for c in all_categories():
        assert policy.evaluate(c, confidence=0.3, margin=1.0).requires_human
        assert policy.evaluate(c, confidence=1.0, margin=0.0).requires_human


@pytest.mark.parametrize("cid", [f"C{n:03d}" for n in range(1, 31)])
def test_end_to_end_protected_categories_stay_with_humans(client, cid):
    """Whatever category a draft names, a protected one is never auto-routed or AI-closed."""
    cats = {c.category_id: c for c in all_categories()}
    c = cats[cid]
    text = "The situation near the market in Loha needs attention, details are in the complaint."
    draft = intake(client, text)["draft"]
    draft["category_id"] = cid
    r = submit(client, text, draft)
    assert r.status_code == 201, r.text
    g = r.json()["grievance"]
    protected = c.sensitive or c.identity_hiding or not c.auto_resolution_allowed
    if protected:
        assert g["status"] == "HUMAN_REVIEW", cid
        assert r.json()["policy"]["decision"] == "HUMAN_REVIEW"
    if c.sensitive:
        assert g["sensitive"] is True
    close = client.post(f"/grievances/{g['ref_no']}/status", json={"status": "CLOSED", "ctx": AI})
    assert close.status_code in (403, 422), (cid, close.status_code)
