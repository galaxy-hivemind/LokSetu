"""One-click demo sign-in: every officer, the supervisor, the admin and one demo citizen."""

import pytest

from app.config import get_settings


def test_lists_every_officer_and_the_supervisors_but_not_the_ai(anon):
    out = anon.get("/auth/demo").json()
    assert len(out["officers"]) == 20
    assert all(o["department_name"] for o in out["officers"])
    assert {s["username"] for s in out["supervisors"]} == {"supervisor", "admin"}
    assert out["citizen_name"] == "Rajhans Magar"
    names = [a["username"] for a in out["officers"] + out["supervisors"]]
    assert "ai-agent" not in names


def test_officer_demo_sign_in_opens_only_the_officer_portal(anon):
    ok = anon.post("/auth/demo/staff", json={"username": "officer.d001", "portal": "officer"})
    assert ok.status_code == 200
    me = anon.get("/auth/me", headers={"Authorization": f"Bearer {ok.json()['access_token']}"})
    assert me.json()["username"] == "officer.d001"
    wrong = anon.post("/auth/demo/staff", json={"username": "officer.d001", "portal": "supervisor"})
    assert wrong.status_code == 404


@pytest.mark.parametrize("username", ["supervisor", "admin"])
def test_supervisor_demo_sign_in(anon, username):
    res = anon.post("/auth/demo/staff", json={"username": username, "portal": "supervisor"})
    assert res.status_code == 200 and res.json()["user"]["username"] == username


def test_ai_account_and_strangers_cannot_be_entered(anon):
    for username in ("ai-agent", "nobody"):
        res = anon.post("/auth/demo/staff", json={"username": username, "portal": "supervisor"})
        assert res.status_code == 404


def test_demo_citizen_is_rajhans_magar_every_time(anon):
    first = anon.post("/auth/demo/citizen").json()
    again = anon.post("/auth/demo/citizen").json()
    assert first["citizen"]["name"] == "Rajhans Magar"
    assert first["citizen"]["id"] == again["citizen"]["id"]
    assert first["citizen"]["email"].endswith(".invalid")
    me = anon.get("/auth/citizen/me", headers={"Authorization": f"Bearer {first['access_token']}"})
    assert me.json()["name"] == "Rajhans Magar"


def test_off_in_production_unless_switched_on(anon, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "environment", "production")
    monkeypatch.setattr(s, "demo_sign_in", None)
    assert anon.get("/auth/demo").status_code == 404
    assert anon.post("/auth/demo/citizen").status_code == 404
    monkeypatch.setattr(s, "demo_sign_in", True)
    assert anon.get("/auth/demo").status_code == 200
