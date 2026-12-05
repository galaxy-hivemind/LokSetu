from tests.conftest import AI, OFFICER


def _status(client, ref, status, ctx, note=None):
    return client.post(
        f"/grievances/{ref}/status", json={"status": status, "ctx": ctx, "note": note}
    )


def test_create_requires_citizen_confirmation(client):
    r = client.post(
        "/grievances",
        json={
            "original_text": "Pothole near school",
            "category_id": "C001",
            "taluka": "Loha",
            "citizen_confirmed_draft": False,
        },
    )
    assert r.status_code == 422


def test_create_copies_policy_from_master(client, make_grievance):
    g = make_grievance("C001")
    assert g["ref_no"].startswith("LS-")
    assert g["department_id"] == "D001"
    assert g["priority"] == "HIGH"
    assert g["sensitive"] is False and g["auto_resolution_allowed"] is True
    assert g["status"] == "SUBMITTED"


def test_unknown_taluka_rejected(client, make_grievance):
    r = client.post(
        "/grievances",
        json={
            "original_text": "Pothole on road",
            "category_id": "C001",
            "taluka": "Mumbai",
            "citizen_confirmed_draft": True,
        },
    )
    assert r.status_code == 422


def test_routine_case_full_loop(client, make_grievance):
    g = make_grievance("C001")
    ref = g["ref_no"]
    r = client.post(f"/grievances/{ref}/assign", json={"ctx": AI})
    assert r.status_code == 200 and r.json()["status"] == "ROUTED"
    assert r.json()["assignee"].startswith("Public Works Department")

    assert _status(client, ref, "IN_PROGRESS", AI).status_code == 200
    assert _status(client, ref, "RESOLVED_PENDING_CONFIRMATION", AI).status_code == 200
    r = client.post(f"/grievances/{ref}/confirm", json={"note": "fixed"})
    assert r.json()["status"] == "CLOSED"

    events = client.get("/webhooks/events", params={"mock_webhook_id": "MOCK-WEBHOOK-D001"}).json()
    assert any(e["event"] == "WORK_ORDER_CREATED" and e["grievance_id"] == g["id"] for e in events)

    audit = client.get("/audit", params={"grievance_ref": ref}).json()
    assert [a["action"] for a in audit] == [
        "create_grievance",
        "assign_department",
        "update_status",
        "update_status",
        "citizen_confirm",
    ]
    ai_entries = [a for a in audit if a["actor"] == "AI_SYSTEM"]
    assert ai_entries and all(a["model"] and a["confidence"] and a["reasoning"] for a in ai_entries)


def test_ai_action_without_reasoning_is_refused(client, make_grievance):
    g = make_grievance("C001")
    r = client.post(f"/grievances/{g['ref_no']}/assign", json={"ctx": {"actor": "AI_SYSTEM"}})
    assert r.status_code == 422
    assert "reasoning" in r.json()["detail"]


def test_sensitive_case_goes_to_human_and_ai_cannot_close(client, make_grievance):
    g = make_grievance("C017", original_text="Harassment near the bus stop every evening")
    ref = g["ref_no"]
    r = client.post(f"/grievances/{ref}/assign", json={"ctx": AI})
    assert r.json()["status"] == "HUMAN_REVIEW"
    assert r.json()["department_id"] == "D017"

    r = _status(client, ref, "CLOSED", AI)
    assert r.status_code == 403
    assert "never be auto-closed" in r.json()["detail"]

    # Even after the full resolution path, the citizen's confirmation does not close it.
    assert _status(client, ref, "IN_PROGRESS", OFFICER).status_code == 200
    assert _status(client, ref, "RESOLVED_PENDING_CONFIRMATION", OFFICER).status_code == 200
    assert _status(client, ref, "CLOSED", AI).status_code == 403
    r = client.post(f"/grievances/{ref}/confirm", json={})
    assert r.json()["status"] == "RESOLVED_PENDING_CONFIRMATION"
    assert _status(client, ref, "CLOSED", OFFICER).json()["status"] == "CLOSED"


def test_identity_is_masked_for_identity_hiding_categories(client, make_grievance):
    g = make_grievance("C018", original_text="Child protection concern in our area")
    assert g["citizen_name"].startswith("[hidden")
    assert g["citizen_contact"] == "[hidden]"
    r = client.get(f"/grievances/{g['ref_no']}", headers={"X-Role": "supervisor"})
    assert r.json()["citizen_name"] == "Test Citizen"


def test_every_sensitive_category_blocks_ai_closure(client, make_grievance):
    for cid in ("C010", "C017", "C018", "C026", "C030"):
        g = make_grievance(cid, original_text="Sensitive test complaint text")
        client.post(f"/grievances/{g['ref_no']}/assign", json={"ctx": AI})
        assert _status(client, g["ref_no"], "CLOSED", AI).status_code == 403, cid


def test_ai_can_never_reject(client, make_grievance):
    g = make_grievance("C006")
    r = _status(client, g["ref_no"], "REJECTED", AI, note="spam")
    assert r.status_code == 403
    assert _status(client, g["ref_no"], "REJECTED", OFFICER).status_code == 403  # reason needed
    r = _status(client, g["ref_no"], "REJECTED", OFFICER, note="Duplicate of a withdrawn request")
    assert r.json()["status"] == "REJECTED"


def test_dispute_reopens_and_escalates(client, make_grievance):
    g = make_grievance("C008", original_text="Drain blocked, water on the road")
    ref = g["ref_no"]
    client.post(f"/grievances/{ref}/assign", json={"ctx": AI})
    _status(client, ref, "IN_PROGRESS", AI)
    _status(client, ref, "RESOLVED_PENDING_CONFIRMATION", AI)
    r = client.post(f"/grievances/{ref}/dispute", json={"note": "Still blocked"})
    assert r.status_code == 200
    assert r.json()["status"] == "REOPENED" and r.json()["escalated"] is True

    alerts = client.get("/alerts").json()
    assert any(a["kind"] == "DISPUTE" and a["grievance_id"] == g["id"] for a in alerts)
    coord = client.get("/webhooks/events", params={"mock_webhook_id": "MOCK-WEBHOOK-D020"}).json()
    assert any(e["event"] == "DISPUTE_RAISED" for e in coord)


def test_invalid_transition(client, make_grievance):
    g = make_grievance("C001")
    assert _status(client, g["ref_no"], "CLOSED", OFFICER).status_code == 422


def test_notify_writes_outbox(client, make_grievance):
    g = make_grievance("C009", original_text="Streetlight out on our lane")
    r = client.post(
        f"/grievances/{g['ref_no']}/notify",
        json={"channel": "WHATSAPP", "message": "Your complaint is registered", "ctx": AI},
    )
    assert r.status_code == 200
    outbox = client.get("/notifications", params={"grievance_id": g["id"]}).json()
    assert outbox[0]["channel"] == "WHATSAPP"


def test_mock_webhook_receiver(client, make_grievance):
    g = make_grievance("C001")
    r = client.post(
        "/webhooks/mock/MOCK-WEBHOOK-D001", json={"event": "WORK_DONE", "ref_no": g["ref_no"]}
    )
    assert r.status_code == 200 and r.json()["grievance_id"] == g["id"]
    assert client.post("/webhooks/mock/NOPE", json={}).status_code == 404


# ---- the AI cannot release a held case; routine cases resolve with the citizen


def _agent_status(client, ref, status):
    return client.post(f"/grievances/{ref}/status", json={"status": status, "ctx": AI})


def test_ai_cannot_release_a_sensitive_case_from_human_review(client, make_grievance):
    g = make_grievance(category_id="C017", taluka="Loha")
    client.post(f"/grievances/{g['ref_no']}/assign", json={"ctx": AI})
    for target in ("IN_PROGRESS", "ROUTED", "RESOLVED_PENDING_CONFIRMATION"):
        assert _agent_status(client, g["ref_no"], target).status_code in (403, 422)
    held = client.get(f"/grievances/{g['ref_no']}").json()
    assert held["status"] == "HUMAN_REVIEW"


def test_ai_cannot_route_a_sensitive_case_directly(client, make_grievance):
    g = make_grievance(category_id="C010", taluka="Nanded")  # created, not yet assigned
    r = _agent_status(client, g["ref_no"], "ROUTED")
    assert r.status_code == 403 and "RULE_SENSITIVE" in r.json()["detail"]


def test_ai_cannot_release_a_low_confidence_human_review_case(client, make_grievance):
    from app import lifecycle
    from app.models import Actor, Grievance, Status

    g = Grievance(
        status=Status.HUMAN_REVIEW,
        sensitive=False,
        identity_hiding=False,
        auto_resolution_allowed=True,
        ref_no="LS-T",
    )
    try:
        lifecycle.check_transition(g, Status.ROUTED, Actor.AI_SYSTEM)
    except lifecycle.PolicyViolation as exc:
        assert "RULE_HUMAN_REVIEW" in str(exc)
    else:
        raise AssertionError("the AI released a case from human review")
    lifecycle.check_transition(g, Status.ROUTED, Actor.HUMAN_OFFICER)  # a person may


def test_work_completed_callback_asks_the_citizen_then_ai_closes(client, make_grievance):
    from tests.conftest import access_code

    g = make_grievance(category_id="C001", taluka="Ardhapur")
    ref = g["ref_no"]
    client.post(f"/grievances/{ref}/assign", json={"ctx": AI})
    # Mark it as auto-routed, as the policy gate would for a routine, confident case.
    from app.db import SessionLocal
    from app.models import Grievance

    with SessionLocal() as db:
        row = db.query(Grievance).filter_by(ref_no=ref).one()
        row.policy_decision = "AUTO_ROUTE"
        db.commit()
    r = client.post(
        "/webhooks/mock/MOCK-WEBHOOK-D001",
        json={"event": "WORK_COMPLETED", "ref_no": ref, "note": "Patched the pothole"},
        headers={"X-Role": "supervisor"},
    )
    assert r.status_code == 200 and r.json()["delivery_status"] == "AUTO_RESOLVE_ASKED_CITIZEN"
    assert client.get(f"/grievances/{ref}").json()["status"] == "RESOLVED_PENDING_CONFIRMATION"
    # The AI has not closed it: only the citizen's confirmation does.
    assert _agent_status(client, ref, "CLOSED").status_code == 403
    done = client.post(f"/grievances/{ref}/confirm", json={"code": access_code(ref)})
    assert done.status_code == 200 and done.json()["status"] == "CLOSED"
    audit = client.get("/audit", params={"grievance_ref": ref}).json()
    steps = [(a["actor"], a["action"], a["model"]) for a in audit]
    assert ("AI_SYSTEM", "auto_resolve", "auto-resolution-v1") in steps
    assert ("CITIZEN", "citizen_confirm", None) in steps
    assert ("AI_SYSTEM", "auto_close", "auto-resolution-v1") in steps


def test_work_completed_on_a_sensitive_case_is_held_for_a_person(client, make_grievance):
    g = make_grievance(category_id="C017", taluka="Loha")
    ref = g["ref_no"]
    client.post(f"/grievances/{ref}/assign", json={"ctx": AI})
    r = client.post(
        "/webhooks/mock/MOCK-WEBHOOK-D017",
        json={"event": "WORK_COMPLETED", "ref_no": ref},
        headers={"X-Role": "supervisor"},
    )
    assert r.json()["delivery_status"] == "HELD_FOR_HUMAN"
    assert client.get(f"/grievances/{ref}").json()["status"] == "HUMAN_REVIEW"
