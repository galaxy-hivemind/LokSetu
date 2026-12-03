"""Citizens (Google) and staff (password) are separate: each portal opens only its own doors."""

import pytest

from app import google_auth
from app.config import get_settings
from tests.conftest import citizen_token

POTHOLE = "There is a big pothole on the main road in Ardhapur near the bus stand"


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def _fake_google(monkeypatch, **claims):
    base = {"sub": "g-123", "email": "asha@example.com", "name": "Asha", "picture": None}
    monkeypatch.setattr(google_auth, "verify_id_token", lambda _c: {**base, **claims})


def test_google_login_creates_and_reuses_a_citizen(anon, monkeypatch):
    _fake_google(monkeypatch, sub="g-new-1", email="Asha.New@Example.com")
    r = anon.post("/auth/google", json={"credential": "x" * 30})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["citizen"]["email"] == "asha.new@example.com"
    again = anon.post("/auth/google", json={"credential": "x" * 30}).json()
    assert again["citizen"]["id"] == body["citizen"]["id"]
    me = anon.get("/auth/citizen/me", headers=_bearer(body["access_token"]))
    assert me.status_code == 200 and me.json()["name"] == "Asha"


def test_google_token_is_checked(anon, monkeypatch):
    monkeypatch.setattr(get_settings(), "google_client_id", None)
    assert anon.post("/auth/google", json={"credential": "x" * 30}).status_code == 503
    monkeypatch.setattr(get_settings(), "google_client_id", "app.apps.googleusercontent.com")

    class R:
        status_code = 200

        def __init__(self, data):
            self._d = data

        def json(self):
            return self._d

    good = {
        "aud": "app.apps.googleusercontent.com",
        "iss": "https://accounts.google.com",
        "email": "a@b.co",
        "email_verified": "true",
        "sub": "1",
    }
    for bad in (
        {**good, "aud": "someone-elses-app"},
        {**good, "iss": "https://evil.example"},
        {**good, "email_verified": "false"},
    ):
        monkeypatch.setattr(google_auth.httpx, "get", lambda *a, _b=bad, **k: R(_b))
        with pytest.raises(Exception) as ei:
            google_auth.verify_id_token("tok")
        assert getattr(ei.value, "status_code", None) == 401
    monkeypatch.setattr(google_auth.httpx, "get", lambda *a, **k: R(good))
    assert google_auth.verify_id_token("tok")["email"] == "a@b.co"


def test_filing_requires_a_citizen_sign_in(anon, client):
    body = {"messages": [{"role": "user", "text": POTHOLE}]}
    assert anon.post("/agent/intake", json=body).status_code == 401
    # A staff token is not a citizen.
    staff = _bearer(client.tokens["officer"])
    assert anon.post("/agent/intake", json=body, headers=staff).status_code == 403


def test_citizen_token_opens_no_staff_route(anon):
    tok = _bearer(citizen_token("g-other", "other@example.com"))
    assert anon.get("/grievances", headers=tok).status_code == 401
    assert anon.get("/auth/users", headers=tok).status_code == 401
    assert anon.get("/insights/summary", headers=tok).status_code in (401, 403, 404)


def test_my_complaints_lists_only_my_own(client, anon):
    mine = citizen_token("g-mine", "mine@example.com")
    theirs = citizen_token("g-theirs", "theirs@example.com")

    def file_one(token, text):
        draft = anon.post(
            "/agent/intake",
            json={"messages": [{"role": "user", "text": text}]},
            headers=_bearer(token),
        ).json()["draft"]
        draft["taluka"] = draft.get("taluka") or "Ardhapur"
        r = anon.post(
            "/agent/submit",
            json={"draft": draft, "original_text": text, "citizen_confirmed": True},
            headers=_bearer(token),
        )
        assert r.status_code == 201, r.text
        return r.json()["grievance"]["ref_no"]

    a = file_one(mine, POTHOLE)
    b = file_one(theirs, "Street light is not working near the school in Mudkhed for a week")
    listed = anon.get("/citizen/grievances", headers=_bearer(mine)).json()
    refs = {row["ref_no"] for row in listed}
    assert a in refs and b not in refs
    assert all(row["access_code"] for row in listed)
    assert anon.get("/citizen/grievances").status_code == 401


def test_each_staff_portal_accepts_only_its_roles(anon):
    def login(user, portal):
        return anon.post(
            "/auth/login",
            json={"username": user, "password": "test-demo-password", "portal": portal},
        )

    assert login("supervisor", "supervisor").status_code == 200
    assert login("supervisor", "officer").status_code == 401
    assert login("officer.d001", "officer").status_code == 200
    assert login("officer.d001", "supervisor").status_code == 401
    # No portal named (API clients, the AI agent account) keeps working as before.
    assert (
        anon.post(
            "/auth/login", json={"username": "supervisor", "password": "test-demo-password"}
        ).status_code
        == 200
    )
