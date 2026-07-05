"""Phase 09 tests – Image Upload & Image Verification.

Tests required:
1.  Upload valid image succeeds.
2.  Invalid MIME/type is rejected.
3.  Oversized file is rejected.
4.  Filename is randomized and original filename/path traversal cannot control storage path.
5.  Upload directory is gitignored.
6.  Post image owner upload allowed.
7.  Non-owner post image upload rejected.
8.  Public image for active public post can be retrieved by allowed viewer.
9.  Private post image cannot be retrieved by random user.
10. Chat image upload allowed for participant.
11. Chat image upload rejected for non-participant.
12. Chat image retrieval rejected for non-participant.
13. Resolved conversation rejects image upload/message.
14. Notification metadata for image message is safe.
15. Existing PII regression samples still do not leak.
"""

from __future__ import annotations

import io
import subprocess
import sys
from pathlib import Path
from uuid import UUID

import pytest

from app.models.image import PostImage
from app.models.notification import Notification
from app.models.user import User
from app.models.post import Post
from app.models.conversation import Conversation
from app.models.match import Match


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_jpeg_bytes(size: int = 512) -> bytes:
    """Construct a valid minimal JPEG byte sequence."""
    # JPEG starts with FF D8 FF and ends with FF D9
    header = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    # Pad with zeroes to reach desired size, then JPEG end marker
    padding = b"\x00" * max(0, size - len(header) - 2)
    return header + padding + b"\xff\xd9"


def _make_png_bytes() -> bytes:
    """Construct a valid 1x1 pixel PNG."""
    import zlib
    import struct

    def chunk(chunk_type: bytes, data: bytes) -> bytes:
        c = chunk_type + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    png_sig = b"\x89PNG\r\n\x1a\n"
    ihdr = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    raw = b"\x00\xff\xff\xff"  # filter + RGB white
    idat = chunk(b"IDAT", zlib.compress(raw))
    iend = chunk(b"IEND", b"")
    return png_sig + ihdr + idat + iend


def _make_webp_bytes() -> bytes:
    """Construct a minimal WEBP-like header (RIFF...WEBP)."""
    size = 20
    size_bytes = size.to_bytes(4, "little")
    return b"RIFF" + size_bytes + b"WEBP" + b"\x00" * size


def _register_and_login(client, email: str, password: str = "Password123!") -> dict:
    client.post("/api/v1/auth/register", json={"email": email, "password": password, "locale": "vi"})
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _create_and_publish_post(client, headers, post_type="lost", category="wallet") -> str:
    payload = {
        "post_type": post_type,
        "category": category,
        "description": f"Test {post_type} item",
        "location_text": "Test Hall A",
        "event_time_start": "2026-06-22T08:00:00+07:00",
        "event_time_end": "2026-06-22T12:00:00+07:00",
        "private_identifying_info": "Sensitive: Nguyen Van A, MSSV: 2251120345, Phone: 0938123432",
    }
    r = client.post("/api/v1/posts/drafts", json=payload, headers=headers)
    assert r.status_code == 201
    post_id = r.json()["id"]

    preview_r = client.post(f"/api/v1/posts/drafts/{post_id}/preview", headers=headers)
    assert preview_r.status_code == 200
    token = preview_r.json()["preview_token"]

    pub_r = client.post(
        f"/api/v1/posts/drafts/{post_id}/publish",
        json={"confirm": True, "preview_token": token},
        headers=headers,
    )
    assert pub_r.status_code == 200
    return post_id


def _setup_active_conversation(client, owner_headers, second_headers):
    """Create active match + conversation between owner and second user."""
    lost_id = _create_and_publish_post(client, owner_headers, "lost")
    found_id = _create_and_publish_post(client, second_headers, "found")

    run_r = client.post(f"/api/v1/posts/{lost_id}/match-candidates/run", headers=owner_headers)
    assert run_r.status_code == 200
    cand_r = client.get(f"/api/v1/posts/{lost_id}/match-candidates", headers=owner_headers)
    candidates = cand_r.json()
    assert len(candidates) > 0

    start_r = client.post(f"/api/v1/match-candidates/{candidates[0]['id']}/start", headers=owner_headers)
    assert start_r.status_code == 200
    data = start_r.json()
    return data["match_id"], data["conversation_id"], lost_id, found_id


# ---------------------------------------------------------------------------
# Test class
# ---------------------------------------------------------------------------

class TestPhase9ImageUpload:

    # 1. Upload valid JPEG succeeds
    def test_upload_valid_jpeg(self, client, auth_headers, db_session):
        post_id = _create_and_publish_post(client, auth_headers, "lost")
        jpeg_data = _make_jpeg_bytes()

        r = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("test.jpg", io.BytesIO(jpeg_data), "image/jpeg")},
            params={"scope": "private"},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["content_type"] == "image/jpeg"
        assert body["size_bytes"] == len(jpeg_data)
        assert "/api/v1/images/" in body["url"]
        assert body["scope"] == "private"

    # 2. Invalid MIME type rejected (text content)
    def test_upload_invalid_mime_rejected(self, client, auth_headers):
        post_id = _create_and_publish_post(client, auth_headers, "lost")
        fake_data = b"This is plain text, not an image."

        r = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("notimage.txt", io.BytesIO(fake_data), "text/plain")},
            params={"scope": "private"},
        )
        assert r.status_code == 415, r.text
        assert r.json()["error_code"] == "unsupported_image_type"

    # 3. Oversized file rejected
    def test_upload_oversized_file_rejected(self, client, auth_headers):
        post_id = _create_and_publish_post(client, auth_headers, "lost")
        # Build a JPEG that exceeds 5 MiB
        header = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
        oversized = header + b"\x00" * (5 * 1024 * 1024 + 1) + b"\xff\xd9"

        r = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("huge.jpg", io.BytesIO(oversized), "image/jpeg")},
            params={"scope": "private"},
        )
        assert r.status_code == 413, r.text
        assert r.json()["error_code"] == "image_too_large"

    # 4. Storage key is randomized; original filename / path traversal has no effect
    def test_filename_randomized_no_path_traversal(self, client, auth_headers, db_session):
        post_id = _create_and_publish_post(client, auth_headers, "lost")
        jpeg_data = _make_jpeg_bytes()

        # Attempt to use a path-traversal filename
        r = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("../../etc/passwd.jpg", io.BytesIO(jpeg_data), "image/jpeg")},
            params={"scope": "private"},
        )
        assert r.status_code == 201, r.text
        image_id = r.json()["id"]

        # Verify storage_key in DB is a UUID-based name, not the user-supplied name
        image = db_session.get(PostImage, UUID(image_id))
        assert image is not None
        storage_key = image.storage_key
        # Must not contain path separators
        assert "/" not in storage_key
        assert "\\" not in storage_key
        assert ".." not in storage_key
        # Must be UUID-like hex + extension
        assert storage_key.endswith(".jpg")
        hex_part = storage_key[:-4]
        assert len(hex_part) == 32
        assert all(c in "0123456789abcdef" for c in hex_part)

    # 5. Upload directory is gitignored
    def test_upload_directory_is_gitignored(self):
        # Find git root by walking up from the test file location
        test_file = Path(__file__).resolve()
        git_root = None
        for parent in test_file.parents:
            if (parent / ".git").exists():
                git_root = parent
                break
        # In the container the source is COPYed (no .git), so `git check-ignore`
        # cannot run there; this invariant is only meaningfully checkable in a repo
        # checkout (e.g. the host). Skip rather than fail when no git root exists.
        if git_root is None:
            pytest.skip("no git root (source is COPYed, not a repo) - gitignore check host-only")

        result = subprocess.run(
            ["git", "check-ignore", "-v", "backend/uploads/"],
            capture_output=True,
            text=True,
            cwd=str(git_root),
        )
        # git check-ignore exits 0 and prints match when path is ignored
        assert "uploads" in result.stdout, (
            f"backend/uploads/ is not gitignored. stdout: {result.stdout!r}, stderr: {result.stderr!r}"
        )


    # 6. Post image owner upload allowed
    def test_post_image_owner_upload_allowed(self, client, auth_headers):
        post_id = _create_and_publish_post(client, auth_headers, "lost")
        r = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("photo.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
            params={"scope": "private"},
        )
        assert r.status_code == 201

    # 7. Non-owner post image upload rejected (403)
    def test_post_image_non_owner_rejected(self, client, auth_headers, get_or_create_second_user_headers):
        post_id = _create_and_publish_post(client, auth_headers, "lost")
        second_headers = get_or_create_second_user_headers()

        r = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=second_headers,
            files={"file": ("photo.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
            params={"scope": "private"},
        )
        assert r.status_code == 403
        assert r.json()["error_code"] == "forbidden"

    # 8. Public image for active post can be retrieved by another authenticated user
    def test_public_image_accessible_to_others(self, client, auth_headers, get_or_create_second_user_headers, db_session):
        post_id = _create_and_publish_post(client, auth_headers, "lost")
        second_headers = get_or_create_second_user_headers()

        # Upload public image
        upload_r = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("public.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
            params={"scope": "public"},
        )
        assert upload_r.status_code == 201
        image_id = upload_r.json()["id"]

        # Second user (non-owner) can retrieve it
        get_r = client.get(f"/api/v1/images/{image_id}", headers=second_headers)
        assert get_r.status_code == 200
        assert get_r.headers["content-type"].startswith("image/jpeg")

    # 9. Private post image cannot be retrieved by random user
    def test_private_image_rejected_for_non_owner(self, client, auth_headers, get_or_create_second_user_headers):
        post_id = _create_and_publish_post(client, auth_headers, "lost")
        second_headers = get_or_create_second_user_headers()

        upload_r = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("private.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
            params={"scope": "private"},
        )
        assert upload_r.status_code == 201
        image_id = upload_r.json()["id"]

        # Second user (non-owner) must be rejected
        get_r = client.get(f"/api/v1/images/{image_id}", headers=second_headers)
        assert get_r.status_code == 403
        assert get_r.json()["error_code"] == "forbidden"

    # 10. Chat image upload allowed for participant
    def test_chat_image_upload_participant_allowed(self, client, auth_headers, get_or_create_second_user_headers):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()
        _, conv_id, _, _ = _setup_active_conversation(client, owner_headers, second_headers)

        r = client.post(
            f"/api/v1/conversations/{conv_id}/images",
            headers=owner_headers,
            files={"file": ("evidence.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["scope"] == "chat"
        assert "/api/v1/images/" in body["url"]

    # 11. Chat image upload rejected for non-participant
    def test_chat_image_upload_non_participant_rejected(
        self, client, auth_headers, get_or_create_second_user_headers, get_or_create_third_user_headers
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()
        third_headers = get_or_create_third_user_headers()
        _, conv_id, _, _ = _setup_active_conversation(client, owner_headers, second_headers)

        r = client.post(
            f"/api/v1/conversations/{conv_id}/images",
            headers=third_headers,
            files={"file": ("evidence.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
        )
        assert r.status_code == 403
        assert r.json()["error_code"] == "forbidden"

    # 12. Chat image retrieval rejected for non-participant
    def test_chat_image_retrieval_rejected_for_non_participant(
        self, client, auth_headers, get_or_create_second_user_headers, get_or_create_third_user_headers
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()
        third_headers = get_or_create_third_user_headers()
        _, conv_id, _, _ = _setup_active_conversation(client, owner_headers, second_headers)

        upload_r = client.post(
            f"/api/v1/conversations/{conv_id}/images",
            headers=owner_headers,
            files={"file": ("evidence.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
        )
        assert upload_r.status_code == 201
        image_id = upload_r.json()["id"]

        # Third user (non-participant) cannot retrieve this chat image
        get_r = client.get(f"/api/v1/images/{image_id}", headers=third_headers)
        assert get_r.status_code == 403
        assert get_r.json()["error_code"] == "forbidden"

    # 13. Resolved conversation rejects image upload
    def test_resolved_conversation_rejects_image_upload(
        self, client, auth_headers, get_or_create_second_user_headers
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()
        match_id, conv_id, _, _ = _setup_active_conversation(client, owner_headers, second_headers)

        # Resolve by submitting all 4 confirmations
        for h in [owner_headers, second_headers]:
            for ct in ["item_identity_confirmed", "handover_completed"]:
                client.post(
                    f"/api/v1/matches/{match_id}/confirmations",
                    json={"confirmation_type": ct},
                    headers=h,
                )

        # Now try to upload an image to the resolved conversation
        r = client.post(
            f"/api/v1/conversations/{conv_id}/images",
            headers=owner_headers,
            files={"file": ("late.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
        )
        assert r.status_code == 400
        assert r.json()["error_code"] == "conversation_closed"

    # 14. Notification metadata for image message is safe (no filenames, no PII)
    def test_image_message_notification_metadata_is_safe(
        self, client, auth_headers, get_or_create_second_user_headers, db_session
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()
        _, conv_id, _, _ = _setup_active_conversation(client, owner_headers, second_headers)

        upload_r = client.post(
            f"/api/v1/conversations/{conv_id}/images",
            headers=owner_headers,
            files={"file": ("../sensitive_document.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
        )
        assert upload_r.status_code == 201

        # Verify notification metadata contains no raw filenames, paths or PII
        notifications = db_session.query(Notification).filter(
            Notification.notification_type == "new_image_message"
        ).all()
        assert len(notifications) >= 1

        pii_samples = [
            "sensitive_document",  # original filename
            "../",  # path traversal
            "Nguyen Van A",  # PII from post
            "0938123432",  # phone
            "2251120345",  # MSSV
        ]
        for notif in notifications:
            meta_str = str(notif.metadata_json)
            for sample in pii_samples:
                assert sample not in meta_str, f"PII found in notification metadata: {sample}"
            # metadata_json should only have conversation_id and image_id
            assert "conversation_id" in notif.metadata_json
            assert "image_id" in notif.metadata_json
            # No filename key
            assert "filename" not in notif.metadata_json
            assert "original_filename" not in notif.metadata_json

    # 15. PII regression – existing sanitizer/privacy invariants still hold
    def test_pii_regression_no_leak_in_image_endpoints(
        self, client, auth_headers, get_or_create_second_user_headers
    ):
        """Ensure image upload/retrieval APIs don't expose PII from private post fields."""
        post_id = _create_and_publish_post(client, auth_headers, "lost")

        upload_r = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("photo.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
            params={"scope": "private"},
        )
        assert upload_r.status_code == 201
        response_text = upload_r.text

        pii_samples = [
            "Nguyen Van A",
            "0938123432",
            "2251120345",
        ]
        for pii in pii_samples:
            assert pii not in response_text, f"PII leaked in upload response: {pii}"

    # Additional: PNG and WEBP are accepted
    def test_upload_valid_png(self, client, auth_headers):
        post_id = _create_and_publish_post(client, auth_headers, "lost")
        png_data = _make_png_bytes()

        r = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("photo.png", io.BytesIO(png_data), "image/png")},
            params={"scope": "private"},
        )
        assert r.status_code == 201, r.text
        assert r.json()["content_type"] == "image/png"

    def test_upload_valid_webp(self, client, auth_headers):
        post_id = _create_and_publish_post(client, auth_headers, "lost")
        webp_data = _make_webp_bytes()

        r = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("photo.webp", io.BytesIO(webp_data), "image/webp")},
            params={"scope": "private"},
        )
        assert r.status_code == 201, r.text
        assert r.json()["content_type"] == "image/webp"

    # Unauthenticated must receive 401
    def test_unauthenticated_upload_rejected(self, client, auth_headers):
        post_id = _create_and_publish_post(client, auth_headers, "lost")
        r = client.post(
            f"/api/v1/posts/{post_id}/images",
            files={"file": ("photo.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
            params={"scope": "private"},
        )
        assert r.status_code == 401

    def test_unauthenticated_private_retrieval_rejected(self, client, auth_headers):
        post_id = _create_and_publish_post(client, auth_headers, "lost")
        upload_r = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("photo.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
            params={"scope": "private"},
        )
        assert upload_r.status_code == 201
        image_id = upload_r.json()["id"]

        r = client.get(f"/api/v1/images/{image_id}")
        assert r.status_code == 401

    def test_unauthenticated_public_retrieval_allowed_for_active_post(self, client, auth_headers):
        post_id = _create_and_publish_post(client, auth_headers, "lost")
        upload_r = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("photo.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
            params={"scope": "public"},
        )
        assert upload_r.status_code == 201
        image_id = upload_r.json()["id"]

        r = client.get(f"/api/v1/images/{image_id}")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("image/jpeg")
