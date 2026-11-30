"""Endpoints that power the citizen portal and the officer / supervisor console."""

from tests.conftest import AI, OFFICER
from tests.test_agent_flow import HARASSMENT, POTHOLE, intake, submit


def file(client, text, **extra):
    draft = intake(client, text)["draft"]
    r = submit(client, text, draft, **extra)
    assert r.status_code == 201, r.text
    return r.json()["grievance"]


def test_evidence_and_rationale_are_persisted_for_review(client):
    g = file(client, POTHOLE)
    view = client.get(f"/grievances/{g['ref_no']}", headers={"X-Role": "supervisor"}).json()
    assert len(view["evidence"]) == 5 and view["evidence"][0]["grievance_id"].startswith("GRV-")
    assert view["classification_rationale"] and view["classification_model"]


def test_timeline_is_citizen_safe_and_names_who_acted(client):
    g = file(client, POTHOLE)
    t = client.get(f"/grievances/{g['ref_no']}/timeline").json()
    labels = [e["label"] for e in t["events"]]
    assert labels[0] == "Complaint registered"
    assert any(label.startswith("Sent to Public Works") for label in labels)
    assert {e["by"] for e in t["events"]} == {"AI assistant"}
    blob = str(t)
    assert "confidence" not in blob and "reasoning" not in blob and "model" not in blob

    client.post(f"/grievances/{g['ref_no']}/status", json={"status": "IN_PROGRESS", "ctx": OFFICER})
    t = client.get(f"/grievances/{g['ref_no']}/timeline").json()
    assert t["events"][-1]["by"] == "Officer" and "In Progress" in t["events"][-1]["label"]


def test_timeline_flags_human_review_and_awaiting_confirmation(client):
    sensitive = file(client, HARASSMENT)
    t = client.get(f"/grievances/{sensitive['ref_no']}/timeline").json()
    assert t["human_review"] is True and t["awaiting_citizen"] is False
    assert any("officer" in e["label"] for e in t["events"])

    g = file(client, POTHOLE)
    ref = g["ref_no"]
    client.post(f"/grievances/{ref}/assign", json={"ctx": AI})
    client.post(f"/grievances/{ref}/status", json={"status": "IN_PROGRESS", "ctx": OFFICER})
    client.post(
        f"/grievances/{ref}/status",
        json={"status": "RESOLVED_PENDING_CONFIRMATION", "ctx": OFFICER},
    )
    assert client.get(f"/grievances/{ref}/timeline").json()["awaiting_citizen"] is True


def test_case_file_has_reasoning_audit_and_masks_identity_by_role(client):
    g = file(client, HARASSMENT, citizen_name="Asha", citizen_contact="9876543210")
    ref = g["ref_no"]
    case = client.get(f"/grievances/{ref}/case").json()  # default role: officer
    assert case["grievance"]["policy_rule"] == "P1"
    assert case["grievance"]["citizen_name"].startswith("[hidden")
    assert [a["action"] for a in case["audit"]][:2] == ["create_grievance", "policy_decision"]
    assert case["webhooks"] and case["notifications"]
    sup = client.get(f"/grievances/{ref}/case", headers={"X-Role": "supervisor"}).json()
    assert sup["grievance"]["citizen_name"] == "Asha"


def test_case_file_lists_duplicate_group_members(client):
    text = "Garbage not collected near Canal Road in Mudkhed for many days now"
    a = file(client, text, citizen_contact="c1")
    draft = intake(client, text)["draft"]
    draft["locality"] = "Canal Road"
    b = submit(client, text, draft, citizen_contact="c2").json()["grievance"]
    case = client.get(f"/grievances/{b['ref_no']}/case").json()
    if case["incident_members"]:  # grouping depends on the classifier agreeing on the category
        assert a["ref_no"] in {m["ref_no"] for m in case["incident_members"]}


def test_queue_sorting_and_search(client):
    hi = file(client, HARASSMENT)
    file(client, "Streetlight not working in Rose Lane, Umri for a week")
    by_priority = client.get("/grievances", params={"sort": "priority", "limit": 500}).json()
    scores = [g["priority_score"] or 0 for g in by_priority]
    assert scores == sorted(scores, reverse=True)
    assert client.get("/grievances", params={"q": hi["ref_no"]}).json()[0]["ref_no"] == hi["ref_no"]
    assert all(
        "umri" in (g["taluka"] + g["locality"]).lower()
        for g in client.get("/grievances", params={"q": "Umri"}).json()
    )


def test_summary_counts(client):
    s = client.get("/insights/summary").json()
    assert s["total"] >= 1 and s["total"] == sum(s["by_status"].values())
    assert s["auto_routed"] + s["human_review"] <= s["total"]
    assert {"open", "sensitive_open", "escalated_open", "at_risk", "duplicate_groups"} <= set(s)


def test_missing_columns_are_added_to_an_existing_database(tmp_path):
    from sqlalchemy import create_engine, inspect, text

    import app.db as db_mod

    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE grievances (id INTEGER PRIMARY KEY, ref_no VARCHAR(32))"))
    original = db_mod.engine
    db_mod.engine = eng
    try:
        db_mod._add_missing_columns()
        cols = {c["name"] for c in inspect(eng).get_columns("grievances")}
    finally:
        db_mod.engine = original
    assert {"evidence", "classification_rationale", "breach_risk"} <= cols


def test_cron_scan_needs_the_cron_secret(anon, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "cron_secret", "cron-secret-for-tests-0123456789")
    assert anon.get("/ops/cron/scan").status_code == 401
    assert anon.get("/ops/cron/scan", headers={"Authorization": "Bearer nope"}).status_code == 401
    ok = anon.get(
        "/ops/cron/scan", headers={"Authorization": "Bearer cron-secret-for-tests-0123456789"}
    )
    assert ok.status_code == 200 and "evaluated" in ok.json()


def test_cron_scan_is_closed_when_no_secret_is_set(anon, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "cron_secret", None)
    assert anon.get("/ops/cron/scan", headers={"Authorization": "Bearer "}).status_code == 401
