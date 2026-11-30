"""The numbers behind the district map."""

import json
from pathlib import Path

from tests.test_agent_flow import intake, submit

GEOJSON = (
    Path(__file__).resolve().parents[2] / "frontend" / "public" / "data" / "nanded-talukas.geojson"
)


def file_in(client, text, taluka, locality):
    draft = intake(client, text)["draft"]
    draft["taluka"], draft["locality"] = taluka, locality
    r = submit(client, text, draft, citizen_contact="demo-geo")
    assert r.status_code == 201, r.text
    return r.json()["grievance"]


def test_every_taluka_is_listed_even_without_cases(client):
    rows = client.get("/insights/geo").json()
    assert len(rows) == 16 and len({r["taluka"] for r in rows}) == 16
    quiet = next(r for r in rows if r["open_cases"] == 0)
    assert (
        quiet["at_risk"] == 0 and quiet["avg_breach_risk"] is None and quiet["top_categories"] == []
    )


def test_counts_follow_the_cases(client):
    before = {r["taluka"]: r for r in client.get("/insights/geo").json()}
    file_in(
        client, "There is a big pothole on the road near the old market", "Kinwat", "Old Market"
    )
    sensitive = file_in(
        client,
        "Some men are harassing women near the bus stop every evening",
        "Kinwat",
        "Bus Stand",
    )
    after = {r["taluka"]: r for r in client.get("/insights/geo").json()}
    k0, k1 = before["Kinwat"], after["Kinwat"]
    assert k1["open_cases"] == k0["open_cases"] + 2
    assert k1["sensitive_open"] == k0["sensitive_open"] + 1
    assert k1["top_priority_score"] >= sensitive["priority_score"]
    assert sum(c["count"] for c in k1["top_categories"]) <= k1["open_cases"]
    assert (
        after["Nanded"]["open_cases"] == before["Nanded"]["open_cases"]
    )  # other talukas untouched


def test_the_map_is_for_oversight_roles_only(client, anon):
    from tests.conftest import login_headers

    assert anon.get("/insights/geo").status_code == 401
    assert (
        client.get("/insights/geo", headers=login_headers(client, "officer.d001")).status_code
        == 403
    )
    assert (
        client.get("/insights/geo", headers=login_headers(client, "supervisor")).status_code == 200
    )


def test_boundary_file_covers_exactly_the_sixteen_talukas(client):
    data = json.loads(GEOJSON.read_text())
    names = {f["properties"]["name"] for f in data["features"]}
    assert names == {r["taluka"] for r in client.get("/insights/geo").json()}
    assert "OpenStreetMap" in data["attribution"]
    for f in data["features"]:
        lon, lat = f["properties"]["label"]
        assert 76.5 < lon < 78.6 and 18.0 < lat < 20.2  # inside Nanded district's rough extent
        assert f["geometry"]["type"] == "MultiPolygon" and f["geometry"]["coordinates"]
