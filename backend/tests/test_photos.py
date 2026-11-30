import io

from PIL import Image

from app import images
from tests.conftest import access_code
from tests.test_agent_flow import HARASSMENT, POTHOLE, intake, submit


def jpeg(color=(200, 30, 30), size=(64, 48), exif=False) -> bytes:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    if exif:
        e = Image.Exif()
        e[0x010F] = "SecretCameraMaker"  # Make
        e[0x8825] = {1: "N", 2: (19.0, 8.0, 0.0)}  # GPS block
        img.save(buf, "JPEG", exif=e)
    else:
        img.save(buf, "JPEG")
    return buf.getvalue()


def case(client, text=POTHOLE):
    out = intake(client, text)
    r = submit(client, text, out["draft"], citizen_name="Asha", citizen_contact="9876543210")
    assert r.status_code == 201, r.text
    return r.json()["grievance"]["ref_no"]


def up_citizen(anon, ref, data, code=None, mime="image/jpeg"):
    return anon.post(
        f"/grievances/{ref}/photos/citizen",
        data={"code": code or access_code(ref)},
        files={"file": ("p.jpg", data, mime)},
    )


def up_staff(client, ref, data, kind="AFTER"):
    return client.post(
        f"/grievances/{ref}/photos",
        data={"kind": kind},
        files={"file": ("p.jpg", data, "image/jpeg")},
    )


def test_sanitize_strips_location_and_camera_data():
    raw = jpeg(exif=True)
    assert b"SecretCameraMaker" in raw
    out = images.sanitize(raw)
    assert b"SecretCameraMaker" not in out.data and b"Exif" not in out.data
    assert out.content_type == "image/jpeg"


def test_sanitize_trusts_bytes_not_content_type(anon, client):
    ref = case(client)
    r = up_citizen(anon, ref, b"<script>alert(1)</script>", mime="image/jpeg")
    assert r.status_code == 422
    assert up_citizen(anon, ref, b"").status_code == 422


def test_citizen_upload_needs_the_access_code(anon, client):
    ref = case(client)
    assert up_citizen(anon, ref, jpeg(), code="WRONG1").status_code == 404
    ok = up_citizen(anon, ref, jpeg())
    assert ok.status_code == 201 and ok.json()["kind"] == "BEFORE"
    assert "data" not in ok.json()


def test_photo_is_private_and_not_cached(anon, client):
    ref = case(client)
    pid = up_citizen(anon, ref, jpeg()).json()["id"]
    code = access_code(ref)
    assert anon.get(f"/photos/{pid}").status_code == 401
    assert anon.get(f"/photos/{pid}", params={"code": "WRONG1"}).status_code == 404
    mine = anon.get(f"/photos/{pid}", params={"code": code})
    assert mine.status_code == 200 and mine.headers["content-type"] == "image/jpeg"
    assert mine.headers["cache-control"] == "private, no-store"
    assert mine.headers["x-content-type-options"] == "nosniff"
    assert client.get(f"/photos/{pid}").status_code == 200  # in-scope staff


def test_citizen_cannot_list_with_wrong_code(anon, client):
    ref = case(client)
    up_citizen(anon, ref, jpeg())
    assert (
        anon.get(f"/grievances/{ref}/photos/citizen", params={"code": "WRONG1"}).status_code == 404
    )
    ok = anon.get(f"/grievances/{ref}/photos/citizen", params={"code": access_code(ref)})
    assert len(ok.json()) == 1


def test_at_most_four_photos_per_kind(anon, client):
    ref = case(client)
    for i in range(4):
        assert up_citizen(anon, ref, jpeg(color=(i * 40, 0, 0))).status_code == 201
    assert up_citizen(anon, ref, jpeg()).status_code == 409


def test_photos_appear_in_case_file_and_timeline(anon, client):
    ref = case(client)
    up_citizen(anon, ref, jpeg())
    up_staff(client, ref, jpeg(color=(0, 200, 0)))
    f = client.get(f"/grievances/{ref}/case").json()
    assert [p["kind"] for p in f["photos"]] == ["BEFORE", "AFTER"]
    tl = anon.get(f"/grievances/{ref}/timeline", params={"code": access_code(ref)}).json()
    labels = " ".join(e["label"] for e in tl["events"])
    assert "You added a photo" in labels and "finished work" in labels


class FakeVision:
    name = "fake-vision"
    last_model = "fake-vision"

    def compare_photos(self, description, category, before, after):
        from app.agents.llm import ImageVerdict

        assert before and after
        return ImageVerdict(
            before_shows_issue=True,
            same_place_likely="cannot_tell",
            after_status="resolved",
            confidence=0.8,
            observations="The hole is filled.",
            limits=["Different light"],
        )


def test_ai_comparison_is_advice_only(anon, client, monkeypatch):
    monkeypatch.setattr("app.api.photos.get_llm", lambda: FakeVision())
    ref = case(client)
    assert client.post(f"/grievances/{ref}/photos/assess").status_code == 422  # nothing to compare
    up_citizen(anon, ref, jpeg())
    up_staff(client, ref, jpeg(color=(0, 200, 0)))
    before_status = client.get(f"/grievances/{ref}").json()["status"]
    r = client.post(f"/grievances/{ref}/photos/assess")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["result"]["after_status"] == "resolved" and "Not verified" in body["note"]
    assert client.get(f"/grievances/{ref}").json()["status"] == before_status
    trail = client.get(f"/grievances/{ref}/case").json()["audit"]
    assert any(a["action"] == "photo_assessment" and a["actor"] == "AI_SYSTEM" for a in trail)


def test_ai_comparison_is_off_for_sensitive_cases(anon, client, monkeypatch):
    monkeypatch.setattr("app.api.photos.get_llm", lambda: FakeVision())
    ref = case(client, HARASSMENT)
    up_citizen(anon, ref, jpeg())
    up_staff(client, ref, jpeg())
    r = client.post(f"/grievances/{ref}/photos/assess")
    assert r.status_code == 403 and "sensitive" in r.json()["detail"]


def test_ai_comparison_needs_a_model(anon, client, monkeypatch):
    monkeypatch.setattr("app.api.photos.get_llm", lambda: None)
    ref = case(client)
    up_citizen(anon, ref, jpeg())
    up_staff(client, ref, jpeg())
    assert client.post(f"/grievances/{ref}/photos/assess").status_code == 503
