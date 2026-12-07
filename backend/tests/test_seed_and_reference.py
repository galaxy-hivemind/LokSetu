def test_health_reports_seeded_data(client):
    h = client.get("/health").json()
    assert h["categories"] == 37  # 30 from the Category Master + 7 LokSetu additions
    assert h["history_cases"] == 800
    assert h["history_embedded"] == 800
    assert h["embedding_provider"] == "hash"


def test_category_master_policy_flags(client):
    sensitive = client.get("/categories", params={"sensitive": True}).json()
    assert {c["category_id"] for c in sensitive} == {"C010", "C017", "C018", "C026", "C030"}
    assert all(not c["auto_resolution_allowed"] for c in sensitive)
    assert all(c["identity_hiding"] for c in sensitive)


def test_departments_have_talukas_and_webhooks(client):
    depts = client.get("/departments").json()
    assert len(depts) == 20
    pwd = next(d for d in depts if d["department_id"] == "D001")
    assert len(pwd["jurisdiction_talukas"]) == 16
    assert pwd["mock_webhook_id"] == "MOCK-WEBHOOK-D001"
    assert pwd["is_real_contact"] is False


def test_history_search_returns_similar_cases(client):
    r = client.post("/history/search", json={"query": "streetlight not working at night", "k": 5})
    assert r.status_code == 200
    body = r.json()
    assert len(body["matches"]) == 5
    sims = [m["similarity"] for m in body["matches"]]
    assert sims == sorted(sims, reverse=True)
    assert body["matches"][0]["case"]["category_id"] == "C009"


def test_history_search_filters(client):
    r = client.post(
        "/history/search",
        json={"query": "water pipeline leak", "category_id": "C003", "taluka": "Loha"},
    )
    matches = r.json()["matches"]
    assert matches
    assert all(
        m["case"]["category_id"] == "C003" and m["case"]["taluka"] == "Loha" for m in matches
    )


def test_history_resolution_days(client):
    cases = client.get("/history", params={"limit": 200}).json()
    resolved = [c for c in cases if c["resolution_date"]]
    assert resolved and all(c["resolution_days"] >= 0 for c in resolved)


def test_hosted_postgres_urls_get_the_psycopg_driver():
    from app.config import Settings

    for given in ("postgres://u:p@h:5432/d", "postgresql://u:p@h:5432/d"):
        assert Settings(database_url=given).database_url == "postgresql+psycopg://u:p@h:5432/d"
    assert Settings(database_url="sqlite:///x.db").database_url == "sqlite:///x.db"
