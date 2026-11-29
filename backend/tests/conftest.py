import os
import tempfile
from pathlib import Path

import pytest

# Configure before the app is imported: throwaway SQLite, offline embeddings, no tracing.
_tmp = Path(tempfile.mkdtemp(prefix="loksetu-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp / 'test.db'}"
os.environ["EMBEDDING_PROVIDER"] = "hash"
os.environ["LLM_PROVIDER"] = "rules"
os.environ["GEMINI_API_KEY"] = ""
os.environ["SARVAM_API_KEY"] = ""
os.environ["SLA_SCAN_MINUTES"] = "0"
os.environ["DEMO_MODE"] = "true"
os.environ["LANGFUSE_PUBLIC_KEY"] = ""
os.environ["LANGFUSE_SECRET_KEY"] = ""
os.environ["N8N_WEBHOOK_URL"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

AI = {
    "actor": "AI_SYSTEM",
    "model": "gemini-2.5-flash",
    "confidence": 0.93,
    "reasoning": "test",
}
OFFICER = {"actor": "HUMAN_OFFICER", "actor_id": "officer-1"}


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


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
