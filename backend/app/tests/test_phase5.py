from __future__ import annotations

from uuid import UUID, uuid4
from datetime import datetime, timezone
import pytest

from app.models.enums import PostStatus, PostType, PostCategory, ReportReason
from app.models.post import Post
from app.models.report import Report


RAW_NAME = "Nguyễn Văn An"
RAW_PHONE = "0938123432"
RAW_EMAIL = "nguyenvana@student.edu.vn"
RAW_LICENSE = "59A1-12345"
RAW_STUDENT_ID = "2251120345"

PII_DESCRIPTION = f"Mat vi cua {RAW_NAME}, SDT: {RAW_PHONE}, email: {RAW_EMAIL}, MSSV: {RAW_STUDENT_ID}"
PII_LOCATION = f"Nha xe B, gap {RAW_NAME} hoac xe {RAW_LICENSE}"


class TestPhase5Endpoints:
    def _create_and_publish_post(
        self, client, auth_headers, description=PII_DESCRIPTION, location=PII_LOCATION, post_type="lost", category="wallet", status=PostStatus.ACTIVE
    ) -> str:
        # Create draft
        payload = {
            "post_type": post_type,
            "category": category,
            "description": description,
            "location_text": location,
            "event_time_start": "2026-06-22T08:00:00+07:00",
            "event_time_end": "2026-06-22T12:00:00+07:00",
            "private_identifying_info": "Sieu nhay cam!",
        }
        res = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert res.status_code == 201
        post_id = res.json()["id"]

        if status == PostStatus.DRAFT:
            return post_id

        # Generate preview to get token
        preview_res = client.post(f"/api/v1/posts/drafts/{post_id}/preview", headers=auth_headers)
        assert preview_res.status_code == 200
        preview_token = preview_res.json()["preview_token"]

        # Publish
        publish_res = client.post(
            f"/api/v1/posts/drafts/{post_id}/publish",
            json={"confirm": True, "preview_token": preview_token},
            headers=auth_headers,
        )
        assert publish_res.status_code == 200

        # If test wants a status other than ACTIVE (e.g. RETURNED, HIDDEN, EXPIRED), we modify DB directly via test helper
        return post_id

    def test_public_feed_only_shows_active_posts(self, client, auth_headers, db_session):
        # Create active post
        active_id = self._create_and_publish_post(client, auth_headers)

        # Create draft post
        draft_id = self._create_and_publish_post(client, auth_headers, status=PostStatus.DRAFT)

        # Create returned post
        returned_id = self._create_and_publish_post(client, auth_headers)
        ret_post = db_session.get(Post, UUID(returned_id))
        ret_post.status = PostStatus.RETURNED
        db_session.add(ret_post)
        db_session.commit()

        # Create hidden post
        hidden_id = self._create_and_publish_post(client, auth_headers)
        hid_post = db_session.get(Post, UUID(hidden_id))
        hid_post.status = PostStatus.HIDDEN
        db_session.add(hid_post)
        db_session.commit()

        # Create expired post
        expired_id = self._create_and_publish_post(client, auth_headers)
        exp_post = db_session.get(Post, UUID(expired_id))
        exp_post.status = PostStatus.EXPIRED
        db_session.add(exp_post)
        db_session.commit()

        # Query feed
        response = client.get("/api/v1/posts")
        assert response.status_code == 200
        data = response.json()

        # Check that only active post is present
        items = data["items"]
        item_ids = [item["id"] for item in items]

        assert active_id in item_ids
        assert draft_id not in item_ids
        assert returned_id not in item_ids
        assert hidden_id not in item_ids
        assert expired_id not in item_ids

    def test_public_feed_is_paginated(self, client, auth_headers):
        # Create multiple posts
        for _ in range(5):
            self._create_and_publish_post(client, auth_headers)

        response = client.get("/api/v1/posts?page=1&size=2")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) <= 2
        assert data["page"] == 1
        assert data["size"] == 2
        assert "total" in data
        assert "pages" in data

    def test_public_feed_and_detail_do_not_leak_private_fields(self, client, auth_headers):
        post_id = self._create_and_publish_post(client, auth_headers)

        # Check feed response
        feed_res = client.get("/api/v1/posts")
        assert feed_res.status_code == 200
        feed_body = feed_res.text
        assert "description_private" not in feed_body
        assert "raw_form_json_private" not in feed_body
        assert "location_text" not in feed_body

        # Check detail response
        detail_res = client.get(f"/api/v1/posts/{post_id}")
        assert detail_res.status_code == 200
        detail_body = detail_res.text
        assert "description_private" not in detail_body
        assert "raw_form_json_private" not in detail_body
        assert "location_text" not in detail_body

    def test_public_feed_filters_work(self, client, auth_headers):
        p1 = self._create_and_publish_post(
            client, auth_headers, description="Looking for keys on the pitch", location="Football Field", post_type="lost", category="key"
        )
        p2 = self._create_and_publish_post(
            client, auth_headers, description="Found an orange wallet in library", location="Library Main Floor", post_type="found", category="wallet"
        )

        # Keyword filter
        res = client.get("/api/v1/posts?keyword=keys")
        ids = [item["id"] for item in res.json()["items"]]
        assert p1 in ids
        assert p2 not in ids

        # Post type filter
        res = client.get("/api/v1/posts?post_type=found")
        ids = [item["id"] for item in res.json()["items"]]
        assert p2 in ids
        assert p1 not in ids

        # Category filter
        res = client.get("/api/v1/posts?category=wallet")
        ids = [item["id"] for item in res.json()["items"]]
        assert p2 in ids
        assert p1 not in ids

        # Location filter
        res = client.get("/api/v1/posts?location=Library")
        ids = [item["id"] for item in res.json()["items"]]
        assert p2 in ids
        assert p1 not in ids

        # Date range filter basic
        res = client.get("/api/v1/posts?start_date=2026-06-22T00:00:00Z&end_date=2026-06-22T23:59:59Z")
        ids = [item["id"] for item in res.json()["items"]]
        assert p1 in ids
        assert p2 in ids

    def test_public_detail_for_active_and_blocked_statuses(self, client, auth_headers, db_session):
        active_id = self._create_and_publish_post(client, auth_headers)
        draft_id = self._create_and_publish_post(client, auth_headers, status=PostStatus.DRAFT)

        # Active detail works
        res = client.get(f"/api/v1/posts/{active_id}")
        assert res.status_code == 200
        assert res.json()["id"] == active_id

        # Draft detail blocked for public detail
        res = client.get(f"/api/v1/posts/{draft_id}")
        assert res.status_code == 404

    def test_my_posts_auth_scoped(self, client, auth_headers, get_or_create_second_user_headers):
        p_mine = self._create_and_publish_post(client, auth_headers)

        second_headers = get_or_create_second_user_headers()
        p_other = self._create_and_publish_post(client, second_headers)

        # Unauthenticated request rejected
        res = client.get("/api/v1/posts/my")
        assert res.status_code == 401

        # Mine should return only my posts
        res = client.get("/api/v1/posts/my", headers=auth_headers)
        assert res.status_code == 200
        ids = [p["id"] for p in res.json()]
        assert p_mine in ids
        assert p_other not in ids

    def test_manual_mark_resolved(self, client, auth_headers, get_or_create_second_user_headers):
        post_id = self._create_and_publish_post(client, auth_headers)
        second_headers = get_or_create_second_user_headers()

        # Non-owner cannot resolve
        res = client.post(f"/api/v1/posts/{post_id}/resolve", headers=second_headers)
        assert res.status_code == 403

        # Owner resolves successfully
        res = client.post(f"/api/v1/posts/{post_id}/resolve", headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["status"] == "returned"

        # Resolved post disappears from public feed & detail
        res = client.get("/api/v1/posts")
        ids = [item["id"] for item in res.json()["items"]]
        assert post_id not in ids

        res = client.get(f"/api/v1/posts/{post_id}")
        assert res.status_code == 404

        # Resolving already resolved (non-active) post rejected
        res = client.post(f"/api/v1/posts/{post_id}/resolve", headers=auth_headers)
        assert res.status_code == 400

    def test_report_post_scenarios(self, client, auth_headers, get_or_create_second_user_headers, db_session):
        post_id = self._create_and_publish_post(client, auth_headers)
        second_headers = get_or_create_second_user_headers()

        # Unauthenticated user cannot report
        res = client.post(f"/api/v1/posts/{post_id}/reports", json={"reason_key": "spam"})
        assert res.status_code == 401

        # Authenticated user can report active post
        res = client.post(f"/api/v1/posts/{post_id}/reports", json={"reason_key": "spam"}, headers=second_headers)
        assert res.status_code == 201
        data = res.json()
        assert data["reason_key"] == "spam"
        assert data["status"] == "open"
        assert "description_private" not in res.text

        # Cannot report non-active post (e.g. draft)
        draft_id = self._create_and_publish_post(client, auth_headers, status=PostStatus.DRAFT)
        res = client.post(f"/api/v1/posts/{draft_id}/reports", json={"reason_key": "spam"}, headers=second_headers)
        assert res.status_code == 404

    def test_privacy_regression(self, client, auth_headers):
        # Create and publish a post containing raw PII in description and location text
        post_id = self._create_and_publish_post(
            client, auth_headers, description=PII_DESCRIPTION, location=PII_LOCATION
        )

        # 1. Inspect public feed API text response
        feed_res = client.get("/api/v1/posts")
        assert feed_res.status_code == 200
        feed_body = feed_res.text

        # Verify no raw PII appears
        assert RAW_NAME not in feed_body
        assert RAW_PHONE not in feed_body
        assert RAW_EMAIL not in feed_body
        assert RAW_LICENSE not in feed_body
        assert RAW_STUDENT_ID not in feed_body

        # 2. Inspect public detail API text response
        detail_res = client.get(f"/api/v1/posts/{post_id}")
        assert detail_res.status_code == 200
        detail_body = detail_res.text

        # Verify no raw PII appears
        assert RAW_NAME not in detail_body
        assert RAW_PHONE not in detail_body
        assert RAW_EMAIL not in detail_body
        assert RAW_LICENSE not in detail_body
        assert RAW_STUDENT_ID not in detail_body
