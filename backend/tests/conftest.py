import os
import re
import tempfile
from pathlib import Path

import pytest

# Configure before the app is imported: throwaway SQLite, offline embeddings, no tracing.
_tmp = Path(tempfile.mkdtemp(prefix="loksetu-test-"))
# Set TEST_DATABASE_URL (an empty Postgres + pgvector database) to run the whole suite on Postgres.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp / 'test.db'}"
os.environ["EMBEDDING_PROVIDER"] = "hash"
os.environ["LLM_PROVIDER"] = "rules"
os.environ["GEMINI_API_KEY"] = ""
os.environ["SARVAM_API_KEY"] = ""
os.environ["SLA_SCAN_MINUTES"] = "0"
os.environ["DEMO_MODE"] = "true"
os.environ["LANGFUSE_PUBLIC_KEY"] = ""
os.environ["LANGFUSE_SECRET_KEY"] = ""
os.environ["N8N_WEBHOOK_URL"] = ""
os.environ["JWT_SECRET"] = "test-secret-not-for-production-0123456789"
os.environ["DEMO_PASSWORD"] = "test-demo-password"
os.environ["PUBLIC_RATE_LIMIT_PER_MINUTE"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

AI = {
    "actor": "AI_SYSTEM",
    "model": "gemini-2.5-flash",
    "confidence": 0.93,
    "reasoning": "test",
}
OFFICER = {"actor": "HUMAN_OFFICER", "actor_id": "officer-1"}


_OVERSIGHT = ("/alerts", "/incidents", "/insights", "/notifications", "/webhooks")
_CITIZEN_CODE = re.compile(r"^/grievances/(LS-[^/]+)/(timeline|confirm|dispute)$")


def access_code(ref_no: str) -> str:
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import Grievance

    with SessionLocal() as db:
        return db.scalar(select(Grievance.access_code).where(Grievance.ref_no == ref_no))


class RoleClient(TestClient):
    """A test client that signs in on every request, so tests read like the old header-based ones.

    - Bodies naming an AI actor are sent with the agent service account's token.
    - `X-Role: supervisor|admin` picks that account; oversight routes default to the supervisor.
    - Everything else uses a district-wide officer who cannot see protected identities.
    - Citizen routes get the complaint's access code filled in unless the test passes one.
    Pass your own `Authorization` header (or use the `anon` fixture) to test real access control.
    """

    tokens: dict[str, str]

    def request(self, method, url, **kw):  # noqa: D102
        headers = dict(kw.pop("headers", None) or {})
        legacy = headers.pop("X-Role", None)
        path = str(url).split("?")[0]
        if "Authorization" not in headers:
            body = kw.get("json")
            ai = (
                isinstance(body, dict)
                and isinstance(body.get("ctx"), dict)
                and body["ctx"].get("actor") in ("AI_SYSTEM", "SYSTEM_SCHEDULER")
            )
            if path.startswith(("/agent", "/citizen")):
                who = "citizen"
            elif ai:
                who = "agent"
            elif legacy in ("supervisor", "admin"):
                who = legacy
            elif path.startswith("/demo"):
                who = "admin"
            elif path.startswith(_OVERSIGHT):
                who = "supervisor"
            else:
                who = "officer"
            headers["Authorization"] = f"Bearer {self.tokens[who]}"
        m = _CITIZEN_CODE.match(path)
        if m and "code" not in str(url) and "Authorization" in headers:
            code = access_code(m.group(1))
            if method.upper() == "GET":
                kw["params"] = {**(kw.get("params") or {}), "code": code}
            elif isinstance(kw.get("json"), dict) and "code" not in kw["json"]:
                kw["json"] = {**kw["json"], "code": code}
        return super().request(method, url, headers=headers, **kw)


def citizen_token(sub: str = "test-citizen", email: str = "citizen@example.com") -> str:
    """A signed-in citizen (the Google check is bypassed: the account is created directly)."""
    from sqlalchemy import select

    from app import auth
    from app.db import SessionLocal
    from app.models import CitizenAccount

    with SessionLocal() as db:
        acct = db.scalar(select(CitizenAccount).where(CitizenAccount.google_sub == sub))
        if acct is None:
            acct = CitizenAccount(google_sub=sub, email=email, name="Test Citizen")
            db.add(acct)
            db.commit()
        return auth.create_citizen_token(acct)[0]


def _token_for(username: str) -> str:
    from app import auth
    from app.db import SessionLocal

    with SessionLocal() as db:
        return auth.create_token(auth.find_user(db, username))[0]


@pytest.fixture(scope="session")
def client():
    from app import auth
    from app.db import SessionLocal
    from app.models import Role, User

    with RoleClient(app) as c:
        with SessionLocal() as db:
            if auth.find_user(db, "test.officer") is None:
                db.add(
                    User(
                        username="test.officer",
                        display_name="Test officer (all departments)",
                        password_hash=auth.hash_password("unused-password-123"),
                        role=Role.OFFICER,
                        scope="all",
                    )
                )
                db.commit()
        c.tokens = {
            "officer": _token_for("test.officer"),
            "supervisor": _token_for("supervisor"),
            "admin": _token_for("admin"),
            "agent": _token_for("ai-agent"),
            "citizen": citizen_token(),
        }
        yield c


@pytest.fixture(scope="session")
def anon(client):
    """No sign-in at all: what the public internet sees."""
    with TestClient(app) as c:
        yield c


def login_headers(client, username: str, password: str = "test-demo-password") -> dict[str, str]:
    r = TestClient(app).post("/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(autouse=True)
def _reset_throttles():
    from app import auth

    auth.reset_throttle()
    yield
    auth.reset_throttle()


@pytest.fixture
def make_grievance(client):
    def _make(category_id="C001", taluka="Ardhapur", **extra):
        body = {
            "original_text": extra.pop(
                "original_text", "Big pothole on the main road near the market"
            ),
            "category_id": category_id,
            "taluka": taluka,
            "locality": "Market Road",
            "language": "en",
            "citizen_name": "Test Citizen",
            "citizen_contact": "+91-0000000000",
            "citizen_confirmed_draft": True,
            **extra,
        }
        r = client.post("/grievances", json=body)
        assert r.status_code == 201, r.text
        return r.json()

    return _make
