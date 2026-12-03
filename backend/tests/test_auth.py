"""Sign-in, roles, department scope, identity visibility and citizen access codes."""

from datetime import timedelta

import jwt
import pytest
from sqlalchemy import select

from app import auth
from app.config import get_settings
from app.db import SessionLocal
from app.models import AuditLog, Grievance, User, utcnow
from tests.conftest import AI, access_code, login_headers
from tests.test_agent_flow import HARASSMENT, POTHOLE, intake, submit

DEMO = "test-demo-password"


class _SignedInCitizen:
    """The anonymous client, but carrying a citizen's Google-session token."""

    def __init__(self, client, token):
        self._c, self._h = client, {"Authorization": f"Bearer {token}"}

    def post(self, url, **kw):
        return self._c.post(url, headers={**self._h, **kw.pop("headers", {})}, **kw)


def file_as_citizen(anon, text, **extra):
    """A complaint filed the way a citizen does: signed in, through the agent."""
    from tests.conftest import citizen_token

    citizen = _SignedInCitizen(anon, citizen_token())
    draft = intake(citizen, text)["draft"]
    r = submit(citizen, text, draft, **extra)
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------- signing in


def test_login_and_me(anon):
    r = anon.post("/auth/login", json={"username": "officer.d001", "password": DEMO})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["expires_in"] > 0
    assert body["user"]["role"] == "officer" and body["user"]["department_id"] == "D001"
    assert "password" not in str(body).lower().replace("password_hash", "")

    me = anon.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.json()["username"] == "officer.d001"


def test_unknown_user_and_wrong_password_look_the_same(anon):
    a = anon.post("/auth/login", json={"username": "nobody", "password": "x"})
    b = anon.post("/auth/login", json={"username": "officer.d001", "password": "wrong"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_repeated_failures_lock_sign_in_for_a_while(anon):
    for _ in range(5):
        assert (
            anon.post("/auth/login", json={"username": "supervisor", "password": "no"}).status_code
            == 401
        )
    locked = anon.post("/auth/login", json={"username": "supervisor", "password": DEMO})
    assert locked.status_code == 429 and "Too many" in locked.json()["detail"]


def test_passwords_are_stored_hashed():
    with SessionLocal() as db:
        hashes = db.scalars(select(User.password_hash)).all()
    assert hashes and all(h.startswith("scrypt$") for h in hashes)
    assert not any(DEMO in h for h in hashes)
    assert auth.verify_password(DEMO, auth.hash_password(DEMO))
    assert not auth.verify_password("other", auth.hash_password(DEMO))


def test_demo_accounts_exist(anon):
    with SessionLocal() as db:
        names = set(db.scalars(select(User.username)))
    assert {"admin", "supervisor", "ai-agent", "officer.d001", "officer.d017"} <= names
    assert len([n for n in names if n.startswith("officer.d")]) == 20


# ---------------------------------------------------------------- who can reach what


@pytest.mark.parametrize(
    "path",
    [
        "/grievances",
        "/grievances/LS-2026-000001",
        "/grievances/LS-2026-000001/case",
        "/audit",
        "/alerts",
        "/incidents",
        "/notifications",
        "/webhooks/events",
        "/insights/summary",
        "/insights/bottlenecks",
        "/history",
        "/auth/me",
        "/auth/users",
    ],
)
def test_staff_endpoints_need_sign_in(anon, path):
    assert anon.get(path).status_code == 401


def test_posting_without_sign_in_is_refused(anon):
    assert (
        anon.post("/grievances/LS-2026-000001/status", json={"status": "CLOSED"}).status_code == 401
    )
    assert anon.post("/alerts/scan").status_code == 401
    assert anon.post("/history/search", json={"query": "pothole"}).status_code == 401


def test_public_endpoints_stay_public(anon):
    assert anon.get("/health").status_code == 200
    assert anon.get("/categories").status_code == 200
    assert anon.get("/departments").status_code == 200
    # The citizen assistant needs a Google sign-in; the reference data stays public.
    r = anon.post("/agent/intake", json={"messages": [{"role": "user", "text": POTHOLE}]})
    assert r.status_code == 401


def test_bad_tokens_are_rejected(anon):
    secret = get_settings().jwt_secret
    expired = jwt.encode(
        {"sub": "1", "role": "admin", "exp": utcnow() - timedelta(minutes=1)},
        secret,
        algorithm="HS256",
    )
    forged = jwt.encode(
        {"sub": "1", "role": "admin", "exp": utcnow() + timedelta(hours=1)},
        "wrong-secret-that-is-long-enough-for-hs256",
        algorithm="HS256",
    )
    for token in (expired, forged, "not-a-token"):
        r = anon.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401, token


def test_role_decides_what_an_account_can_do(client):
    officer = login_headers(client, "officer.d001")
    supervisor = login_headers(client, "supervisor")
    assert client.get("/insights/summary", headers=officer).status_code == 403
    assert client.post("/alerts/scan", headers=officer).status_code == 403
    assert client.get("/auth/users", headers=supervisor).status_code == 403
    assert client.get("/insights/summary", headers=supervisor).status_code == 200


# ---------------------------------------------------------------- department scope and identity


def test_officers_only_see_their_own_departments_cases(client, anon):
    road = file_as_citizen(anon, POTHOLE)["grievance"]
    safety = file_as_citizen(anon, HARASSMENT, citizen_name="Asha", citizen_contact="9876543210")[
        "grievance"
    ]
    assert road["department_id"] == "D001" and safety["department_id"] == "D017"

    d001 = login_headers(client, "officer.d001")
    d017 = login_headers(client, "officer.d017")
    mine = {
        g["ref_no"] for g in client.get("/grievances", params={"limit": 500}, headers=d001).json()
    }
    assert road["ref_no"] in mine and safety["ref_no"] not in mine

    for path in (f"/grievances/{safety['ref_no']}", f"/grievances/{safety['ref_no']}/case"):
        assert client.get(path, headers=d001).status_code == 403
    assert (
        client.post(
            f"/grievances/{safety['ref_no']}/status", json={"status": "IN_PROGRESS"}, headers=d001
        ).status_code
        == 403
    )
    assert (
        client.get("/audit", params={"grievance_ref": safety["ref_no"]}, headers=d001).status_code
        == 403
    )
    assert (
        client.get("/audit", headers=d001).status_code == 403
    )  # no whole-system audit for a scoped officer

    assert client.get(f"/grievances/{safety['ref_no']}/case", headers=d017).status_code == 200


def test_identity_is_shown_only_to_those_allowed(client, anon):
    g = file_as_citizen(anon, HARASSMENT, citizen_name="Asha", citizen_contact="9876543210")[
        "grievance"
    ]
    ref = g["ref_no"]
    url = f"/grievances/{ref}"
    assert (
        client.get(url, headers=login_headers(client, "officer.d017")).json()["citizen_name"]
        == "Asha"
    )
    assert (
        client.get(url, headers=login_headers(client, "supervisor")).json()["citizen_name"]
        == "Asha"
    )
    assert client.get(url, headers=login_headers(client, "admin")).json()["citizen_name"] == "Asha"
    # a district-wide officer without the identity privilege, and the AI agent, see it masked
    assert client.get(url).json()["citizen_name"].startswith("[hidden")
    assert (
        client.get(url, headers=login_headers(client, "ai-agent")).json()["citizen_contact"]
        == "[hidden]"
    )


# ---------------------------------------------------------------- the audit trail cannot be forged


def _last_audit(client, ref):
    entries = client.get(
        "/audit", params={"grievance_ref": ref}, headers=login_headers(client, "supervisor")
    ).json()
    return entries[-1]


def test_a_human_cannot_record_an_action_as_the_ai(client, anon):
    ref = file_as_citizen(anon, POTHOLE)["grievance"]["ref_no"]
    d001 = login_headers(client, "officer.d001")
    r = client.post(
        f"/grievances/{ref}/status", json={"status": "IN_PROGRESS", "ctx": AI}, headers=d001
    )
    assert r.status_code == 200, r.text
    last = _last_audit(client, ref)
    assert last["actor"] == "HUMAN_OFFICER" and last["actor_id"] == "officer.d001"
    assert last["model"] is None and last["confidence"] is None


def test_the_agent_account_may_act_as_ai_but_never_as_a_human(client, anon):
    ref = file_as_citizen(anon, POTHOLE)["grievance"]["ref_no"]
    agent = login_headers(client, "ai-agent")
    posing = {"actor": "HUMAN_OFFICER", "actor_id": "officer.d001"}
    assert (
        client.post(
            f"/grievances/{ref}/notify", json={"message": "hello", "ctx": posing}, headers=agent
        ).status_code
        == 403
    )
    ok = client.post(
        f"/grievances/{ref}/notify", json={"message": "hello", "ctx": AI}, headers=agent
    )
    assert ok.status_code == 200
    assert _last_audit(client, ref)["actor"] == "AI_SYSTEM"
    assert (
        client.post(
            f"/grievances/{ref}/notify", json={"message": "hello"}, headers=agent
        ).status_code
        == 403
    )


def test_the_ai_still_cannot_close_a_sensitive_case_through_the_api(client, anon):
    ref = file_as_citizen(anon, HARASSMENT)["grievance"]["ref_no"]
    r = client.post(
        f"/grievances/{ref}/status",
        json={"status": "CLOSED", "ctx": AI},
        headers=login_headers(client, "ai-agent"),
    )
    assert r.status_code in (403, 422)
    assert (
        client.get(f"/grievances/{ref}", headers=login_headers(client, "supervisor")).json()[
            "status"
        ]
        == "HUMAN_REVIEW"
    )


# ---------------------------------------------------------------- citizens: access code


def test_the_submit_response_carries_the_access_code_and_the_message_mentions_it(anon):
    out = file_as_citizen(anon, POTHOLE)
    code = out["access_code"]
    assert len(code) == 6 and code in out["notification"]
    assert access_code(out["grievance"]["ref_no"]) == code
    assert out["grievance"].get("access_code") is None  # not part of the staff-facing record


def test_tracking_needs_the_reference_and_the_code(anon):
    out = file_as_citizen(anon, POTHOLE)
    ref, code = out["grievance"]["ref_no"], out["access_code"]
    assert anon.get(f"/grievances/{ref}/timeline").status_code == 422  # code is required
    wrong = anon.get(f"/grievances/{ref}/timeline", params={"code": "AAAAAA"})
    assert wrong.status_code == 404 and "No complaint matches" in wrong.json()["detail"]
    missing = anon.get("/grievances/LS-2026-999999/timeline", params={"code": code})
    assert (
        missing.status_code == 404 and missing.json() == wrong.json()
    )  # no way to tell which part failed
    ok = anon.get(f"/grievances/{ref}/timeline", params={"code": code.lower()})
    assert ok.status_code == 200 and ok.json()["ref_no"] == ref


def test_a_wrong_code_cannot_confirm_or_dispute(client, anon):
    out = file_as_citizen(anon, POTHOLE)
    ref, code = out["grievance"]["ref_no"], out["access_code"]
    ai = login_headers(client, "ai-agent")
    officer = login_headers(client, "officer.d001")
    client.post(f"/grievances/{ref}/assign", json={"ctx": AI}, headers=ai)
    client.post(f"/grievances/{ref}/status", json={"status": "IN_PROGRESS"}, headers=officer)
    client.post(
        f"/grievances/{ref}/status",
        json={"status": "RESOLVED_PENDING_CONFIRMATION"},
        headers=officer,
    )

    for kind in ("confirm", "dispute"):
        r = anon.post(f"/grievances/{ref}/{kind}", json={"code": "ZZZZZZ", "note": "x"})
        assert r.status_code == 404
    status = client.get(f"/grievances/{ref}", headers=officer).json()["status"]
    assert status == "RESOLVED_PENDING_CONFIRMATION"

    done = anon.post(f"/grievances/{ref}/confirm", json={"code": code})
    assert done.status_code == 200
    body = done.json()
    assert body["status"] == "CLOSED"
    # what a citizen gets back carries none of the internal AI fields or personal data
    for field in (
        "ai_summary",
        "evidence",
        "classification_rationale",
        "priority_factors",
        "trace_id",
        "citizen_name",
        "citizen_contact",
    ):
        assert body[field] is None, field


def test_a_citizen_cannot_read_the_staff_record(anon):
    ref = file_as_citizen(anon, POTHOLE)["grievance"]["ref_no"]
    assert anon.get(f"/grievances/{ref}").status_code == 401


# ---------------------------------------------------------------- accounts


def test_admin_manages_accounts(client):
    admin = login_headers(client, "admin")
    body = {
        "username": "new.officer",
        "display_name": "New officer",
        "password": "a-long-enough-password",
        "role": "officer",
        "department_id": "D002",
    }
    assert (
        client.post(
            "/auth/users", json=body, headers=login_headers(client, "supervisor")
        ).status_code
        == 403
    )
    created = client.post("/auth/users", json=body, headers=admin)
    assert created.status_code == 201 and created.json()["scope"] == "department"
    assert client.post("/auth/users", json=body, headers=admin).status_code == 409
    assert (
        client.post(
            "/auth/users",
            json={**body, "username": "no.dept", "department_id": None},
            headers=admin,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/auth/users", json={**body, "username": "weak", "password": "short"}, headers=admin
        ).status_code
        == 422
    )

    token_headers = login_headers(client, "new.officer", "a-long-enough-password")
    assert client.get("/auth/me", headers=token_headers).status_code == 200

    uid = created.json()["id"]
    assert (
        client.patch(f"/auth/users/{uid}", json={"active": False}, headers=admin).status_code == 200
    )
    assert (
        client.get("/auth/me", headers=token_headers).status_code == 401
    )  # existing token stops working
    assert TestClientLogin(client, "new.officer", "a-long-enough-password") == 401


def TestClientLogin(client, username, password):  # noqa: N802 - tiny helper
    from fastapi.testclient import TestClient

    from app.main import app

    return (
        TestClient(app)
        .post("/auth/login", json={"username": username, "password": password})
        .status_code
    )


def test_an_admin_cannot_lock_themselves_out(client):
    admin = login_headers(client, "admin")
    me = client.get("/auth/me", headers=admin).json()
    assert (
        client.patch(f"/auth/users/{me['id']}", json={"active": False}, headers=admin).status_code
        == 422
    )


def test_changing_your_own_password(client):
    admin = login_headers(client, "admin")
    create = client.post(
        "/auth/users",
        json={
            "username": "pw.test",
            "display_name": "Pw",
            "password": "first-password-1",
            "role": "supervisor",
            "scope": "all",
        },
        headers=admin,
    )
    assert create.status_code == 201
    mine = login_headers(client, "pw.test", "first-password-1")
    assert (
        client.post(
            "/auth/password",
            json={"current_password": "nope", "new_password": "second-password-2"},
            headers=mine,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/auth/password",
            json={"current_password": "first-password-1", "new_password": "second-password-2"},
            headers=mine,
        ).status_code
        == 204
    )
    assert TestClientLogin(client, "pw.test", "first-password-1") == 401
    assert TestClientLogin(client, "pw.test", "second-password-2") == 200


# ---------------------------------------------------------------- abuse limits


def test_public_endpoints_are_rate_limited(anon, client, monkeypatch):
    monkeypatch.setattr(get_settings(), "public_rate_limit_per_minute", 3)
    hdr = {"Authorization": f"Bearer {client.tokens['citizen']}"}
    codes = [
        anon.post(
            "/agent/intake",
            json={"messages": [{"role": "user", "text": POTHOLE}]},
            headers=hdr,
        ).status_code
        for _ in range(5)
    ]
    assert codes[:3] == [200, 200, 200] and codes[3:] == [429, 429]


def test_cross_origin_requests_are_limited_to_configured_origins(anon):
    allowed = anon.options(
        "/health",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"
    other = anon.options(
        "/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in other.headers


def test_audit_entries_from_agent_flow_are_still_ai(client, anon):
    out = file_as_citizen(anon, POTHOLE)
    ref = out["grievance"]["ref_no"]
    with SessionLocal() as db:
        g = db.scalar(select(Grievance).where(Grievance.ref_no == ref))
        actors = set(db.scalars(select(AuditLog.actor).where(AuditLog.grievance_id == g.id)))
    assert actors == {"AI_SYSTEM"}
