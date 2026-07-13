"""Student-card image privacy + server-redacted public derivative contract.

Ordinary public uploads remain public. Generic student_card uploads stay
private. Only the dedicated server-redacted path may publish a public
derivative with durable provenance. No OCR/face detection claims.
"""

from __future__ import annotations

import io
import json

from PIL import Image, ImageDraw

from app.models.enums import ImageScope
from app.models.image import PostImage


def _make_solid_png(size: tuple[int, int] = (200, 150), color=(200, 200, 200)) -> bytes:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_jpeg_bytes(size: int = 512) -> bytes:
    """Minimal magic-byte JPEG used only for generic upload scope tests."""
    header = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    padding = b"\x00" * max(0, size - len(header) - 2)
    return header + padding + b"\xff\xd9"


def _register_and_login(client, email: str, password: str = "Password123!") -> dict:
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "locale": "vi"},
    )
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _create_publish(client, auth_headers, category: str, description: str) -> str:
    draft = client.post(
        "/api/v1/posts/drafts",
        json={
            "post_type": "found",
            "category": category,
            "description": description,
            "location_text": "Library desk",
            "private_identifying_info": "FAKE-PRIVATE-MARKER-NOT-FOR-PUBLIC",
        },
        headers=auth_headers,
    )
    assert draft.status_code == 201, draft.text
    post_id = draft.json()["id"]

    preview = client.post(f"/api/v1/posts/drafts/{post_id}/preview", headers=auth_headers)
    assert preview.status_code == 200
    token = preview.json()["preview_token"]

    publish = client.post(
        f"/api/v1/posts/drafts/{post_id}/publish",
        json={"confirm": True, "preview_token": token},
        headers=auth_headers,
    )
    assert publish.status_code == 200, publish.text
    return post_id


def _create_draft(client, auth_headers, category: str, description: str) -> str:
    draft = client.post(
        "/api/v1/posts/drafts",
        json={
            "post_type": "found",
            "category": category,
            "description": description,
            "location_text": "Cafeteria",
        },
        headers=auth_headers,
    )
    assert draft.status_code == 201, draft.text
    return draft.json()["id"]


def _sample_pixel(png_bytes: bytes, x: int, y: int) -> tuple[int, int, int]:
    with Image.open(io.BytesIO(png_bytes)) as img:
        rgb = img.convert("RGB")
        return rgb.getpixel((x, y))


def test_student_card_public_upload_forced_private(client, db_session):
    headers = _register_and_login(client, "student-card-img-privacy@example.edu")
    post_id = _create_publish(
        client,
        headers,
        "student_card",
        "FAKE synthetic student-card-like item for privacy tests only.",
    )

    upload = client.post(
        f"/api/v1/posts/{post_id}/images",
        headers=headers,
        files={"file": ("card.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
        params={"scope": "public"},
    )
    assert upload.status_code == 201, upload.text
    body = upload.json()
    assert body["scope"] == ImageScope.PRIVATE.value
    assert body.get("server_redaction_applied") is False

    image = db_session.get(PostImage, body["id"])
    assert image is not None
    assert image.scope == ImageScope.PRIVATE or getattr(image.scope, "value", image.scope) == "private"
    assert image.server_redaction_applied is False

    detail = client.get(f"/api/v1/posts/{post_id}")
    assert detail.status_code == 200
    assert detail.json()["public_image_ids"] == []

    anon = client.get(f"/api/v1/images/{body['id']}")
    assert anon.status_code in (401, 403)

    other = _register_and_login(client, "student-card-img-other@example.edu")
    denied = client.get(f"/api/v1/images/{body['id']}", headers=other)
    assert denied.status_code == 403


def test_ordinary_electronics_public_upload_stays_public(client):
    """Headphones-equivalent ordinary item (electronics) public contract."""
    headers = _register_and_login(client, "electronics-img-public@example.edu")
    post_id = _create_publish(
        client,
        headers,
        "electronics",
        "FAKE synthetic black over-ear headphones for ordinary image tests.",
    )

    png = _make_solid_png(color=(40, 40, 40))
    upload = client.post(
        f"/api/v1/posts/{post_id}/images",
        headers=headers,
        files={"file": ("headphones.png", io.BytesIO(png), "image/png")},
        params={"scope": "public"},
    )
    assert upload.status_code == 201, upload.text
    image_id = upload.json()["id"]
    assert upload.json()["scope"] == ImageScope.PUBLIC.value
    assert upload.json().get("server_redaction_applied") is False

    detail = client.get(f"/api/v1/posts/{post_id}")
    assert detail.status_code == 200
    assert detail.json()["public_image_ids"] == [image_id]

    feed = client.get("/api/v1/posts")
    assert feed.status_code == 200
    item = next(p for p in feed.json()["items"] if p["id"] == post_id)
    assert image_id in item["public_image_ids"]

    image_resp = client.get(f"/api/v1/images/{image_id}")
    assert image_resp.status_code == 200
    assert image_resp.headers["content-type"].startswith("image/")

    other = _register_and_login(client, "electronics-img-other@example.edu")
    other_view = client.get(f"/api/v1/images/{image_id}", headers=other)
    assert other_view.status_code == 200


def test_ordinary_wallet_public_upload_stays_public(client):
    headers = _register_and_login(client, "wallet-img-public@example.edu")
    post_id = _create_publish(
        client,
        headers,
        "wallet",
        "FAKE synthetic brown wallet with campus sticker.",
    )

    png = _make_solid_png(color=(180, 140, 100))
    upload = client.post(
        f"/api/v1/posts/{post_id}/images",
        headers=headers,
        files={"file": ("wallet.png", io.BytesIO(png), "image/png")},
        params={"scope": "public"},
    )
    assert upload.status_code == 201, upload.text
    image_id = upload.json()["id"]
    assert upload.json()["scope"] == ImageScope.PUBLIC.value

    detail = client.get(f"/api/v1/posts/{post_id}")
    assert detail.status_code == 200
    assert detail.json()["public_image_ids"] == [image_id]

    feed = client.get("/api/v1/posts")
    assert feed.status_code == 200
    item = next(p for p in feed.json()["items"] if p["id"] == post_id)
    assert image_id in item["public_image_ids"]

    image_resp = client.get(f"/api/v1/images/{image_id}")
    assert image_resp.status_code == 200
    assert image_resp.headers["content-type"].startswith("image/")


def test_server_redacted_student_card_requires_rectangle(client):
    headers = _register_and_login(client, "card-redact-empty@example.edu")
    post_id = _create_draft(
        client,
        headers,
        "student_card",
        "FAKE synthetic student card for empty-rect server redaction test.",
    )
    png = _make_solid_png()
    resp = client.post(
        f"/api/v1/posts/{post_id}/images/server-redacted",
        headers=headers,
        files={"file": ("card.png", io.BytesIO(png), "image/png")},
        data={"rectangles": json.dumps([])},
    )
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "redaction_rectangles_required"


def test_server_redacted_student_card_rejects_non_card_category(client):
    headers = _register_and_login(client, "card-redact-wallet@example.edu")
    post_id = _create_draft(
        client,
        headers,
        "wallet",
        "FAKE synthetic wallet cannot use student-card redaction endpoint.",
    )
    png = _make_solid_png()
    resp = client.post(
        f"/api/v1/posts/{post_id}/images/server-redacted",
        headers=headers,
        files={"file": ("wallet.png", io.BytesIO(png), "image/png")},
        data={
            "rectangles": json.dumps([{"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.2}]),
        },
    )
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "server_redaction_category_required"


def test_server_redacted_student_card_public_derivative(client, db_session):
    headers = _register_and_login(client, "card-redact-ok@example.edu")
    draft_id = _create_draft(
        client,
        headers,
        "student_card",
        "FAKE synthetic student card for server-redacted public derivative.",
    )

    # Source: light gray with a bright non-black patch that will be burned.
    img = Image.new("RGB", (200, 150), (200, 200, 200))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 69, 69], fill=(255, 0, 0))
    src_buf = io.BytesIO()
    img.save(src_buf, format="PNG")
    source_png = src_buf.getvalue()

    rects = [{"x": 0.1, "y": 0.1333, "w": 0.25, "h": 0.3333}]  # covers red zone
    upload = client.post(
        f"/api/v1/posts/{draft_id}/images/server-redacted",
        headers=headers,
        files={"file": ("card.png", io.BytesIO(source_png), "image/png")},
        data={"rectangles": json.dumps(rects)},
    )
    assert upload.status_code == 201, upload.text
    body = upload.json()
    assert body["scope"] == ImageScope.PUBLIC.value
    assert body["server_redaction_applied"] is True
    assert body["redaction_rect_count"] == 1
    assert body["content_type"] == "image/png"
    image_id = body["id"]

    image_row = db_session.get(PostImage, image_id)
    assert image_row is not None
    assert image_row.server_redaction_applied is True
    assert image_row.redaction_rect_count == 1
    assert image_row.scope == ImageScope.PUBLIC or getattr(image_row.scope, "value", None) == "public"

    # Publish so public retrieve is allowed for non-owners/anonymous.
    preview = client.post(f"/api/v1/posts/drafts/{draft_id}/preview", headers=headers)
    assert preview.status_code == 200
    token = preview.json()["preview_token"]
    publish = client.post(
        f"/api/v1/posts/drafts/{draft_id}/publish",
        json={"confirm": True, "preview_token": token},
        headers=headers,
    )
    assert publish.status_code == 200, publish.text

    detail = client.get(f"/api/v1/posts/{draft_id}")
    assert detail.status_code == 200
    assert detail.json()["public_image_ids"] == [image_id]

    feed = client.get("/api/v1/posts")
    assert feed.status_code == 200
    item = next(p for p in feed.json()["items"] if p["id"] == draft_id)
    assert image_id in item["public_image_ids"]

    image_resp = client.get(f"/api/v1/images/{image_id}")
    assert image_resp.status_code == 200
    assert image_resp.headers["content-type"].startswith("image/")
    out_bytes = image_resp.content
    # Burned zone near red patch should be black; control pixel stays light gray.
    assert _sample_pixel(out_bytes, 45, 45) == (0, 0, 0)
    control = _sample_pixel(out_bytes, 150, 120)
    assert control[0] > 150 and control[1] > 150 and control[2] > 150

    # Derivative is not the raw source bytes.
    assert out_bytes != source_png

    other = _register_and_login(client, "card-redact-viewer@example.edu")
    other_view = client.get(f"/api/v1/images/{image_id}", headers=other)
    assert other_view.status_code == 200


def test_raw_student_card_never_public_even_after_client_claim(client, db_session):
    """Client-side redactionApplied boolean cannot make raw bytes public."""
    headers = _register_and_login(client, "card-raw-claim@example.edu")
    post_id = _create_publish(
        client,
        headers,
        "student_card",
        "FAKE synthetic student card raw claim privacy test.",
    )
    png = _make_solid_png()
    upload = client.post(
        f"/api/v1/posts/{post_id}/images",
        headers=headers,
        files={"file": ("client-redacted.png", io.BytesIO(png), "image/png")},
        params={"scope": "public"},
    )
    assert upload.status_code == 201
    body = upload.json()
    assert body["scope"] == "private"
    assert body["server_redaction_applied"] is False

    detail = client.get(f"/api/v1/posts/{post_id}")
    assert detail.json()["public_image_ids"] == []
