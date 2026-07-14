"""Phase 12B: Security / Privacy Audit Tests.

Focus areas:
1. Public feed/detail do not include private fields.
2. Admin report list does not include private fields/raw PII.
3. Non-admin cannot access admin reports/actions.
4. Non-owner cannot access draft private fields.
5. Non-participant cannot read conversation/messages.
6. Private post image not accessible to non-owner.
7. Chat image not accessible to non-participant.
8. Notification metadata is PII-safe.
9. Hidden/returned/expired posts excluded from feed.
10. AI disabled mode still has deterministic preview/publish.
"""

from __future__ import annotations

import io
from uuid import UUID

import pytest

from app.core.security import hash_password
from app.models.enums import ImageScope, Locale, PostStatus, UserRole
from app.models.post import Post
from app.models.user import User


RAW_NAME = "Nguyễn Văn An"
RAW_PHONE = "0938123432"
RAW_EMAIL = "nguyenvana@student.edu.vn"
RAW_LICENSE = "59A1-12345"
RAW_STUDENT_ID = "2251120345"


class TestPhase12SecurityPrivacy:

    def _create_admin(self, db_session) -> dict[str, str]:
        """Create admin user and return login token headers."""
        from app.core.security import create_access_token

        admin = User(
            email="admin_sec@example.edu",
            password_hash=hash_password("Password123!"),
            role=UserRole.ADMIN,
            locale=Locale.EN,
        )
        db_session.add(admin)
        db_session.commit()
        token = create_access_token(user_id=admin.id, role=UserRole.ADMIN)
        return {"Authorization": f"Bearer {token}"}

    def _create_and_publish_post(self, client, auth_headers, **overrides):
        """Create a draft and publish it. Returns post_id."""
        payload = {
            "post_type": overrides.get("post_type", "lost"),
            "category": overrides.get("category", "wallet"),
            "description": overrides.get(
                "description",
                f"Mat vi cua {RAW_NAME}, SDT: {RAW_PHONE}, email: {RAW_EMAIL}",
            ),
            "location_text": overrides.get(
                "location_text", f"Nha xe B, gap {RAW_NAME} hoac xe {RAW_LICENSE}"
            ),
            "event_time_start": "2026-06-22T08:00:00+07:00",
            "event_time_end": "2026-06-22T12:00:00+07:00",
            "private_identifying_info": f"MSSV: {RAW_STUDENT_ID}",
            "raw_form_json_private": {
                "email": RAW_EMAIL,
                "student_id": RAW_STUDENT_ID,
            },
        }
        draft_res = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert draft_res.status_code == 201
        post_id = draft_res.json()["id"]

        preview_res = client.post(f"/api/v1/posts/drafts/{post_id}/preview", headers=auth_headers)
        assert preview_res.status_code == 200
        preview_token = preview_res.json()["preview_token"]

        publish_res = client.post(
            f"/api/v1/posts/drafts/{post_id}/publish",
            json={"confirm": True, "preview_token": preview_token},
            headers=auth_headers,
        )
        assert publish_res.status_code == 200
        return post_id

    def _create_public_post_and_verify_private_excluded(
        self, client, auth_headers, api_path: str
    ):
        """Helper: create a post, call api_path, verify no private fields."""
        post_id = self._create_and_publish_post(client, auth_headers)
        response = client.get(api_path)
        assert response.status_code == 200
        body_text = response.text
        assert RAW_PHONE not in body_text, f"Raw phone leaked in {api_path}"
        assert RAW_EMAIL not in body_text, f"Raw email leaked in {api_path}"
        assert RAW_STUDENT_ID not in body_text, f"Raw student ID leaked in {api_path}"
        assert RAW_LICENSE not in body_text, f"Raw license leaked in {api_path}"
        assert "description_private" not in body_text
        assert "raw_form_json_private" not in body_text
        return post_id

    # --- Test 1: Public feed/detail exclude private fields ---

    def test_public_feed_excludes_private_fields(
        self, client, auth_headers
    ):
        """1. Public feed response must not contain private fields."""
        self._create_public_post_and_verify_private_excluded(client, auth_headers, "/api/v1/posts")

    def test_public_post_detail_excludes_private_fields(
        self, client, auth_headers
    ):
        """1b. Public post detail must not contain private fields."""
        post_id = self._create_public_post_and_verify_private_excluded(
            client, auth_headers, "/api/v1/posts"
        )
        detail_res = client.get(f"/api/v1/posts/{post_id}")
        assert detail_res.status_code == 200
        body = detail_res.text
        assert "description_private" not in body
        assert "raw_form_json_private" not in body
        assert RAW_PHONE not in body
        assert RAW_EMAIL not in body

    def test_public_feed_and_detail_expose_only_public_image_ids(
        self, client, auth_headers
    ):
        """Public responses may expose only PUBLIC-scope image ids."""
        post_id = self._create_and_publish_post(client, auth_headers)

        public_upload = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("public.jpg", io.BytesIO(b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9'), "image/jpeg")},
            params={"scope": "public"},
        )
        assert public_upload.status_code == 201
        public_image_id = public_upload.json()["id"]

        private_upload = client.post(
            f"/api/v1/posts/{post_id}/images",
            headers=auth_headers,
            files={"file": ("private.jpg", io.BytesIO(b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9'), "image/jpeg")},
            params={"scope": "private"},
        )
        assert private_upload.status_code == 201
        private_image_id = private_upload.json()["id"]

        detail_res = client.get(f"/api/v1/posts/{post_id}")
        assert detail_res.status_code == 200
        detail_data = detail_res.json()
        assert detail_data["public_image_ids"] == [public_image_id]
        assert private_image_id not in detail_data["public_image_ids"]

        feed_res = client.get("/api/v1/posts")
        assert feed_res.status_code == 200
        feed_post = next(item for item in feed_res.json()["items"] if item["id"] == post_id)
        assert feed_post["public_image_ids"] == [public_image_id]
        assert private_image_id not in feed_post["public_image_ids"]

        my_posts_res = client.get("/api/v1/posts/my", headers=auth_headers)
        assert my_posts_res.status_code == 200
        my_post = next(item for item in my_posts_res.json() if item["id"] == post_id)
        assert my_post["public_image_ids"] == [public_image_id]
        assert private_image_id not in my_post["public_image_ids"]

    # --- Test 2: Admin report list excludes private fields ---

    def test_admin_report_list_excludes_private_fields(
        self, client, auth_headers, get_or_create_second_user_headers, db_session
    ):
        """2. Admin report queue must expose only public-safe post summary."""
        admin_headers = self._create_admin(db_session)
        second_headers = get_or_create_second_user_headers()
        post_id = self._create_and_publish_post(client, auth_headers)

        # Report the post
        report_res = client.post(
            f"/api/v1/posts/{post_id}/reports",
            json={"reason_key": "privacy"},
            headers=second_headers,
        )
        assert report_res.status_code == 201

        # Admin lists reports
        list_res = client.get("/api/v1/admin/reports", headers=admin_headers)
        assert list_res.status_code == 200
        body = list_res.text
        assert "description_private" not in body
        assert "raw_form_json_private" not in body
        assert "location_text" not in body
        assert RAW_PHONE not in body
        assert RAW_EMAIL not in body
        assert RAW_LICENSE not in body
        assert RAW_STUDENT_ID not in body

    # --- Test 3: Non-admin cannot access admin reports ---

    def test_non_admin_cannot_access_admin_reports(
        self, client, auth_headers
    ):
        """3. Non-admin gets 403 for admin endpoints."""
        res = client.get("/api/v1/admin/reports", headers=auth_headers)
        assert res.status_code == 403
        res2 = client.post("/api/v1/admin/reports/00000000-0000-0000-0000-000000000000/hide", headers=auth_headers)
        assert res2.status_code == 403

    # --- Test 4: Non-owner cannot access draft ---

    def test_non_owner_cannot_access_draft(
        self, client, auth_headers, get_or_create_second_user_headers
    ):
        """4. Non-owner gets 403 for draft detail and preview."""
        # User 1 creates a draft
        payload = {
            "post_type": "lost",
            "category": "wallet",
            "description": "Test draft private data.",
            "location_text": "Library",
        }
        draft_res = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert draft_res.status_code == 201
        post_id = draft_res.json()["id"]

        # User 2 tries to read draft
        second_headers = get_or_create_second_user_headers()
        get_res = client.get(f"/api/v1/posts/drafts/{post_id}", headers=second_headers)
        assert get_res.status_code == 403

        preview_res = client.post(f"/api/v1/posts/drafts/{post_id}/preview", headers=second_headers)
        assert preview_res.status_code == 403

        publish_res = client.post(
            f"/api/v1/posts/drafts/{post_id}/publish",
            json={"confirm": True, "preview_token": "fake"},
            headers=second_headers,
        )
        assert publish_res.status_code == 403

    # --- Test 5: Non-participant cannot read conversation ---

    def test_non_participant_cannot_access_conversation(
        self, client, auth_headers, get_or_create_second_user_headers
    ):
        """5. Non-participant gets 403 for conversation detail/messages."""
        second_headers = get_or_create_second_user_headers()

        # Two participants create matching posts
        lost_id = self._create_and_publish_post(client, auth_headers, post_type="lost")
        found_id = self._create_and_publish_post(client, second_headers, post_type="found")

        # Run candidates from lost side
        run_res = client.post(
            f"/api/v1/posts/{lost_id}/match-candidates/run", headers=auth_headers
        )
        assert run_res.status_code == 200

        candidates = client.get(
            f"/api/v1/posts/{lost_id}/match-candidates", headers=auth_headers
        )
        assert candidates.status_code == 200
        candidate_list = candidates.json()
        if not candidate_list:
            pytest.skip("No match candidate generated - skipping conversation test")

        # Start matching
        candidate_id = candidate_list[0]["id"]
        start_res = client.post(
            f"/api/v1/match-candidates/{candidate_id}/start", headers=auth_headers
        )
        assert start_res.status_code == 200
        conv_id = start_res.json()["conversation_id"]

        # Third user (non-participant) tries to read conversation
        client.post(
            "/api/v1/auth/register",
            json={"email": "nonpart@example.edu", "password": "Password123!", "locale": "en"},
        )
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "nonpart@example.edu", "password": "Password123!"},
        )
        assert login_res.status_code == 200
        nonpart_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        conv_res = client.get(f"/api/v1/conversations/{conv_id}", headers=nonpart_headers)
        assert conv_res.status_code == 403

        msg_res = client.get(
            f"/api/v1/conversations/{conv_id}/messages", headers=nonpart_headers
        )
        assert msg_res.status_code == 403

    # --- Test 6: Private post image not accessible to non-owner ---

    def test_private_image_not_accessible_to_non_owner(
        self, client, auth_headers, get_or_create_second_user_headers, db_session
    ):
        """6. Private-scope post image rejects non-owner access."""
        from app.models.image import PostImage

        post_id = self._create_and_publish_post(client, auth_headers)

        # Get the owner user from db
        user = db_session.query(User).filter(User.email == "user1@example.edu").first()
        assert user is not None

        image = PostImage(
            owner_user_id=user.id,
            post_id=UUID(post_id) if post_id else None,
            storage_key="test_storage_key.jpg",
            content_type="image/jpeg",
            size_bytes=1000,
            scope=ImageScope.PRIVATE,
        )
        db_session.add(image)
        db_session.commit()
        image_id = image.id

        # Non-owner tries to access
        second_headers = get_or_create_second_user_headers()
        get_res = client.get(f"/api/v1/images/{image_id}", headers=second_headers)
        assert get_res.status_code == 403

        # Owner can access (may 404 if file not on disk, but access control passed)
        owner_res = client.get(f"/api/v1/images/{image_id}", headers=auth_headers)
        assert owner_res.status_code in (200, 404)

    # --- Test 7: Chat image not accessible to non-participant ---

    def test_chat_image_not_accessible_to_non_participant(
        self, client, auth_headers, get_or_create_second_user_headers, db_session
    ):
        """7. Chat-scope image rejects non-participant access."""
        from app.models.image import PostImage
        from app.models.conversation import Conversation
        from app.models.match import Match

        second_headers = get_or_create_second_user_headers()

        # Get users
        user1 = db_session.query(User).filter(User.email == "user1@example.edu").first()
        user2 = db_session.query(User).filter(User.email == "user2@example.edu").first()
        assert user1 is not None and user2 is not None

        # Create two posts and a match/conversation
        lost_id = self._create_and_publish_post(client, auth_headers, post_type="lost")
        found_id = self._create_and_publish_post(client, second_headers, post_type="found")

        # Get the Post objects
        lost_post = db_session.get(Post, UUID(lost_id))
        found_post = db_session.get(Post, UUID(found_id))

        # Create match and conversation
        match = Match(
            lost_post_id=lost_post.id,
            found_post_id=found_post.id,
            status="active",
            created_by_user_id=user1.id,
        )
        db_session.add(match)
        db_session.flush()

        conv = Conversation(
            match_id=match.id,
            status="active",
        )
        db_session.add(conv)
        db_session.flush()

        # Create chat image owned by user1
        chat_image = PostImage(
            owner_user_id=user1.id,
            conversation_id=conv.id,
            storage_key="test_chat_image.jpg",
            content_type="image/jpeg",
            size_bytes=1000,
            scope=ImageScope.CHAT,
        )
        db_session.add(chat_image)
        db_session.commit()
        chat_image_id = chat_image.id

        # Register a non-participant
        client.post(
            "/api/v1/auth/register",
            json={"email": "nonpart2@example.edu", "password": "Password123!", "locale": "en"},
        )
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "nonpart2@example.edu", "password": "Password123!"},
        )
        assert login_res.status_code == 200
        nonpart_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        # Non-participant tries to access chat image
        get_res = client.get(f"/api/v1/images/{chat_image_id}", headers=nonpart_headers)
        assert get_res.status_code == 403

        # Participant can access
        part_res = client.get(f"/api/v1/images/{chat_image_id}", headers=auth_headers)
        assert part_res.status_code in (200, 404)

    # --- Test 8: Notification metadata is PII-safe ---

    def test_notification_metadata_is_pii_safe(
        self, client, auth_headers, get_or_create_second_user_headers, db_session
    ):
        """8. Notification metadata must only contain IDs, not raw PII."""
        from app.models.notification import Notification

        second_headers = get_or_create_second_user_headers()

        user1 = db_session.query(User).filter(User.email == "user1@example.edu").first()
        user2 = db_session.query(User).filter(User.email == "user2@example.edu").first()
        assert user1 is not None and user2 is not None

        # Create a notification directly with safe metadata
        notification = Notification(
            recipient_user_id=user2.id,
            actor_user_id=user1.id,
            notification_type="new_message",
            entity_type="conversation",
            entity_id=UUID("00000000-0000-0000-0000-000000000001"),
            title_key="notifications.new_message.title",
            message_key="notifications.new_message.message",
            metadata_json={
                "conversation_id": "00000000-0000-0000-0000-000000000001",
                "message_id": "00000000-0000-0000-0000-000000000002",
            },
        )
        db_session.add(notification)
        db_session.commit()

        # Recipient reads notifications
        notif_res = client.get("/api/v1/notifications", headers=second_headers)
        assert notif_res.status_code == 200
        body = notif_res.text
        # No raw PII should appear
        assert RAW_PHONE not in body
        assert RAW_EMAIL not in body
        assert RAW_NAME not in body
        assert RAW_STUDENT_ID not in body
        # metadata must be JSON with IDs only
        data = notif_res.json()
        assert len(data) >= 1
        meta = data[0].get("metadata_json", {})
        assert isinstance(meta, dict)
        # Verify no unexpected keys
        for key in meta:
            assert key in ("conversation_id", "message_id"), f"Unexpected key in metadata: {key}"

    # --- Test 9: Hidden/returned posts excluded from feed ---

    def test_hidden_post_excluded_from_feed(
        self, client, auth_headers, db_session
    ):
        """9. Hidden posts must not appear in public feed."""
        from app.models.enums import PostStatus

        post_id = self._create_and_publish_post(client, auth_headers)

        # Verify post appears in feed
        feed_res = client.get("/api/v1/posts")
        assert feed_res.status_code == 200
        ids_before = [item["id"] for item in feed_res.json()["items"]]
        assert post_id in ids_before

        # Manually hide the post
        post = db_session.get(Post, UUID(post_id))
        assert post is not None
        post.status = PostStatus.HIDDEN
        db_session.add(post)
        db_session.commit()
        db_session.expire_all()

        # Verify post excluded from feed
        feed_res = client.get("/api/v1/posts")
        assert feed_res.status_code == 200
        ids_after = [item["id"] for item in feed_res.json()["items"]]
        assert post_id not in ids_after

    def test_returned_post_excluded_from_feed(
        self, client, auth_headers
    ):
        """9b. Returned posts must not appear in public feed."""
        post_id = self._create_and_publish_post(client, auth_headers)

        # Resolve (mark returned)
        resolve_res = client.post(f"/api/v1/posts/{post_id}/resolve", headers=auth_headers)
        assert resolve_res.status_code == 200

        # Check feed
        feed_res = client.get("/api/v1/posts")
        assert feed_res.status_code == 200
        ids = [item["id"] for item in feed_res.json()["items"]]
        assert post_id not in ids

    # --- Test 10: AI disabled mode still has deterministic preview/publish ---

    def test_ai_disabled_deterministic_preview_publish(
        self, client, auth_headers, monkeypatch
    ):
        """10. With USE_LOCAL_AI=false, preview/publish must be deterministic."""
        from app.core.config import get_settings

        monkeypatch.setattr(get_settings(), "use_local_ai", False)

        payload = {
            "post_type": "lost",
            "category": "wallet",
            "description": f"Mat vi cua {RAW_NAME}, SDT: {RAW_PHONE}",
            "location_text": "Thu vien",
        }
        draft_res = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert draft_res.status_code == 201
        post_id = draft_res.json()["id"]

        preview_res = client.post(f"/api/v1/posts/drafts/{post_id}/preview", headers=auth_headers)
        assert preview_res.status_code == 200
        preview = preview_res.json()

        # Title must be deterministic
        assert preview["title_public"] == "[Thất lạc] Ví - Thu vien"
        # Description must contain masked (not raw) PII
        assert "093 *** **32" in preview["description_public"]
        assert RAW_PHONE not in preview["description_public"]
        # Location must be sanitized
        assert preview["location_public"] == "Thu vien"

        # Publish must use deterministic sanitizer (no AI rewrite)
        preview_token = preview["preview_token"]
        publish_res = client.post(
            f"/api/v1/posts/drafts/{post_id}/publish",
            json={"confirm": True, "preview_token": preview_token},
            headers=auth_headers,
        )
        assert publish_res.status_code == 200
        published = publish_res.json()
        assert "093 *** **32" in published["description_public"]
        assert RAW_PHONE not in published["description_public"]
