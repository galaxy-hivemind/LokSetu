from app import priority
from app.models import Category, Grievance
from app.sla import SlaModel
from tests.test_agent_flow import intake, submit
from tests.test_policy import cat

DRAIN = "Drain is blocked near Shivaji Nagar in Degloor and dirty water is overflowing on the road"


def file_case(
    client, text, locality="Shivaji Nagar", taluka="Degloor", contact=None, name=None, category=None
):
    draft = intake(client, text)["draft"]
    draft["locality"], draft["taluka"] = locality, taluka
    if category:
        draft["category_id"] = category  # the citizen picked it on the confirmation card
    r = submit(client, text, draft, citizen_contact=contact, citizen_name=name)
    assert r.status_code == 201, r.text
    return r.json()["grievance"]


def age(client, ref, days):
    assert client.post(f"/demo/age/{ref}", params={"days": days}).status_code == 200


# ---------------------------------------------------------------- duplicates


def test_three_reports_become_one_incident_with_three_references(client):
    texts = [
        DRAIN,
        "The drain near Shivaji Nagar in Degloor is blocked, dirty water overflowing on the road",
        "Blocked drain near Shivaji Nagar, Degloor: dirty water is overflowing onto the road",
    ]
    cases = [
        file_case(client, t, contact=f"90000000{i}", name=f"Citizen {i}")
        for i, t in enumerate(texts)
    ]
    refs = [c["ref_no"] for c in cases]
    assert len(set(refs)) == 3

    incidents = [
        i for i in client.get("/incidents").json() if set(refs) <= set(i["grievance_refs"])
    ]
    assert len(incidents) == 1 and len(incidents[0]["grievance_refs"]) == 3

    for c in cases:
        view = client.get(f"/grievances/{c['ref_no']}", headers={"X-Role": "admin"}).json()
        assert view["incident_id"] == incidents[0]["id"]
        outbox = client.get("/notifications", params={"grievance_id": c["id"]}).json()
        assert any("linked with" in n["message"] for n in outbox), c["ref_no"]
        audit = client.get("/audit", params={"grievance_ref": c["ref_no"]}).json()
        assert any(a["action"] == "link_to_incident" for a in audit)


def test_different_category_same_place_is_not_grouped(client):
    a = file_case(
        client, "Streetlight is not working near Gandhi Chowk in Umri", "Gandhi Chowk", "Umri"
    )
    b = file_case(
        client, "Big pothole near Gandhi Chowk in Umri damaging vehicles", "Gandhi Chowk", "Umri"
    )
    assert a["category_id"] != b["category_id"]
    assert client.get(f"/grievances/{b['ref_no']}").json()["incident_id"] is None


def test_reports_outside_the_time_window_are_not_grouped(client):
    text = "Garbage has not been collected in Station Road, Naigaon for many days"
    first = file_case(client, text, "Station Road", "Naigaon")
    age(client, first["ref_no"], 10)
    second = file_case(client, text, "Station Road", "Naigaon")
    assert client.get(f"/grievances/{second['ref_no']}").json()["incident_id"] is None


def test_grouping_never_drops_or_merges_grievances(client):
    text = "Water pipeline is leaking continuously near Temple Road in Kandhar"
    a = file_case(client, text, "Temple Road", "Kandhar", contact="911")
    b = file_case(client, text, "Temple Road", "Kandhar", contact="911")
    assert a["ref_no"] != b["ref_no"]
    for g in (a, b):
        assert client.get(f"/grievances/{g['ref_no']}").status_code == 200


# ---------------------------------------------------------------- priority


def test_priority_has_visible_factors_and_grows_with_distinct_citizens(client):
    one = file_case(
        client,
        "No water supply in the whole colony near Hill View, Biloli",
        "Hill View",
        "Biloli",
        contact="1",
    )
    f1 = one["priority_factors"]
    assert one["priority_score"] == sum(
        f1[k] for k in ("severity", "urgency", "affected_population", "vulnerability")
    )
    two = file_case(
        client,
        "No water supply in the whole colony near Hill View, Biloli",
        "Hill View",
        "Biloli",
        contact="2",
    )
    again = client.get(f"/grievances/{one['ref_no']}").json()
    assert again["priority_factors"]["affected_population"] > f1["affected_population"]
    assert two["priority_factors"]["detail"]["distinct_citizens_in_incident"] == 2


def test_same_citizen_reporting_repeatedly_counts_once(client):
    text = "Pipeline leakage near Old Market, Hadgaon, water wasting all day"
    file_case(client, text, "Old Market", "Hadgaon", contact="777")
    again = file_case(client, text, "Old Market", "Hadgaon", contact="777")
    assert again["priority_factors"]["detail"]["distinct_citizens_in_incident"] == 1


def test_volume_cannot_outrank_a_sensitive_case(client):
    sensitive = file_case(
        client,
        "Some men are harassing women near the bus stop in Loha every evening",
        "Bus Stand",
        "Loha",
    )
    lights = "Streetlight not working in Rose Lane, Mahur for a week"
    for i in range(5):
        last = file_case(client, lights, "Rose Lane", "Mahur", contact=f"55{i}")
    assert last["priority_factors"]["affected_population"] <= 25
    assert (
        sensitive["priority_score"]
        > client.get(f"/grievances/{last['ref_no']}").json()["priority_score"]
    )
    assert sensitive["priority"] == "CRITICAL"


def test_priority_never_drops_below_the_master_floor():
    c = cat(default_priority="HIGH")
    g = Grievance(
        description="small thing",
        original_text="small thing",
        urgency="LOW",
        sensitive=False,
        priority="HIGH",
    )
    res = priority.score_priority(g, c, 1)
    assert res.label == "HIGH" and res.score < 50


def test_vulnerable_groups_and_scope_raise_the_score():
    c = cat(default_priority="MEDIUM")
    base = Grievance(
        description="road broken",
        original_text="road broken",
        urgency="MEDIUM",
        sensitive=False,
        priority="MEDIUM",
    )
    rich = Grievance(
        description="road broken near school; children, elderly in the whole village",
        original_text="x",
        urgency="MEDIUM",
        sensitive=False,
        priority="MEDIUM",
    )
    assert priority.score_priority(rich, c).score > priority.score_priority(base, c).score


# ---------------------------------------------------------------- SLA prediction


def test_sla_model_risk_behaviour(client):
    from app.db import SessionLocal

    with SessionLocal() as db:
        model = SlaModel(db)
    assert model.risk("C008", 2, 3.0).risk == 1.0  # already breached
    fresh, late = model.risk("C008", 2, 0.1), model.risk("C008", 2, 1.5)
    assert 0 <= fresh.risk <= 1 and late.risk >= 0.7 and "past C008" in late.basis
    assert model.risk("C014", 15, 1.0).risk < 0.7  # long SLA, history usually inside it
    assert model.risk("C999", 5, 1.0).risk > 0  # unknown category: falls back to the prior


def alerts_for(client, g, kind):
    return [
        a
        for a in client.get("/alerts", params={"open_only": False}).json()
        if a["grievance_id"] == g["id"] and a["kind"] == kind
    ]


def test_proactive_alert_before_breach_and_no_duplicates(client):
    g = file_case(
        client,
        "Blocked drain near Fort Road in Dharmabad, water on the road",
        "Fort Road",
        "Dharmabad",
        category="C008",
    )
    client.post("/alerts/scan")
    assert alerts_for(client, g, "SLA_RISK") == []  # young case: no alert

    age(client, g["ref_no"], 1.2)  # 60% of the 2-day SLA used, not yet breached
    summary = client.post("/alerts/scan").json()
    assert summary["evaluated"] >= 1
    [alert] = alerts_for(client, g, "SLA_RISK")
    assert "Statistical estimate" in alert["message"] and alert["raised_by"] == "SYSTEM_SCHEDULER"

    assert client.post("/alerts/scan").status_code == 200
    assert len(alerts_for(client, g, "SLA_RISK")) == 1  # no repeat alert

    view = client.get(f"/grievances/{g['ref_no']}").json()
    assert view["escalated"] is True and view["breach_risk"] >= 0.7
    events = client.get("/webhooks/events").json()
    assert any(e["event"] == "SLA_RISK_RAISED" and e["grievance_id"] == g["id"] for e in events)
    audit = client.get(
        "/audit", params={"grievance_ref": g["ref_no"], "actor": "SYSTEM_SCHEDULER"}
    ).json()
    assert audit and audit[0]["reasoning"]


def test_breach_raises_district_level_alert(client):
    g = file_case(
        client,
        "Garbage not collected at Market Yard in Kinwat for days",
        "Market Yard",
        "Kinwat",
        category="C006",
    )
    age(client, g["ref_no"], 5)
    client.post("/alerts/scan")
    [alert] = alerts_for(client, g, "SLA_BREACHED")
    assert alert["level"] == "DISTRICT"


def test_recurring_issue_is_flagged_once(client):
    for i in range(3):
        file_case(
            client,
            f"Garbage heap number {i} at Zzz Colony in Ardhapur is not cleared",
            "Zzz Colony",
            "Ardhapur",
            contact=f"zz{i}",
        )
    client.post("/alerts/scan")
    client.post("/alerts/scan")
    rec = [
        a
        for a in client.get("/alerts", params={"open_only": False}).json()
        if a["kind"] == "RECURRENCE" and "zzz colony" in a["message"]
    ]
    assert len(rec) == 1 and rec[0]["level"] == "DISTRICT"


def test_bottleneck_insights(client):
    rows = client.get("/insights/bottlenecks").json()
    assert len(rows) == 20
    assert {"department", "open_cases", "at_risk", "historical_sla_breach_rate"} <= set(rows[0])
    assert rows[0]["at_risk"] >= rows[-1]["at_risk"]
    risk = client.get("/insights/sla-risk").json()
    assert risk and "Not a verified fact" in risk[0]["note"]


def test_demo_age_unknown_case_404(client):
    assert client.post("/demo/age/LS-NOPE", params={"days": 1}).status_code == 404


def test_category_model_import_sanity():
    assert Category.__tablename__ == "categories"
