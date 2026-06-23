from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import UUID, uuid4
import pytest
from sqlalchemy.exc import IntegrityError

from app.models.enums import PostStatus, PostType
from app.models.post import Post
from app.models.match import Match
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.notification import Notification
from app.models.audit_log import AuditLog
from app.models.match_candidate import MatchCandidate
from app.models.user import User
from app.services.matches import MatchService


RAW_NAME = "Nguyễn Văn An"
RAW_PHONE = "0938123432"
RAW_EMAIL = "nguyenvana@student.edu.vn"
RAW_LICENSE = "59A1-12345"
RAW_STUDENT_ID = "2251120345"

PII_DESCRIPTION = f"Mat vi cua {RAW_NAME}, SDT: {RAW_PHONE}, email: {RAW_EMAIL}, MSSV: {RAW_STUDENT_ID}"
PII_LOCATION = f"Nha xe B, gap {RAW_NAME} hoac xe {RAW_LICENSE}"


class TestPhase7Endpoints:
    def _create_and_publish_post(
        self,
        client,
        auth_headers,
        description=PII_DESCRIPTION,
        location=PII_LOCATION,
        post_type="lost",
        category="wallet",
        status=PostStatus.ACTIVE,
        db_session=None,
        event_time_start="2026-06-22T08:00:00+07:00",
        event_time_end="2026-06-22T12:00:00+07:00",
        private_identifying_info="Sieu nhay cam!",
        raw_form_json_private=None,
    ) -> str:
        payload = {
            "post_type": post_type,
            "category": category,
            "description": description,
            "location_text": location,
            "event_time_start": event_time_start,
            "event_time_end": event_time_end,
            "private_identifying_info": private_identifying_info,
            "raw_form_json_private": raw_form_json_private or {"secret": "data"},
        }
        res = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert res.status_code == 201
        post_id = res.json()["id"]

        if status == PostStatus.DRAFT:
            return post_id

        preview_res = client.post(f"/api/v1/posts/drafts/{post_id}/preview", headers=auth_headers)
        assert preview_res.status_code == 200
        preview_token = preview_res.json()["preview_token"]

        publish_res = client.post(
            f"/api/v1/posts/drafts/{post_id}/publish",
            json={"confirm": True, "preview_token": preview_token},
            headers=auth_headers,
        )
        assert publish_res.status_code == 200

        if status != PostStatus.ACTIVE and db_session is not None:
            post_obj = db_session.get(Post, UUID(post_id))
            post_obj.status = status
            db_session.add(post_obj)
            db_session.commit()

        return post_id

    def test_start_matching_atomic_success(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        # 1. Create and publish source (lost) and candidate (found) posts
        src_id = self._create_and_publish_post(client, owner_headers, post_type="lost", category="wallet")
        cand_id = self._create_and_publish_post(client, second_headers, post_type="found", category="wallet")

        # 2. Run matching to generate a candidate
        run_res = client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        assert run_res.status_code == 200

        cand_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        assert cand_res.status_code == 200
        candidates = cand_res.json()
        assert len(candidates) > 0
        candidate_id = candidates[0]["id"]

        # 3. Start matching
        start_res = client.post(f"/api/v1/match-candidates/{candidate_id}/start", headers=owner_headers)
        assert start_res.status_code == 200
        start_data = start_res.json()
        match_id = UUID(start_data["match_id"])
        conversation_id = UUID(start_data["conversation_id"])
        assert start_data["status"] == "active"

        # 4. Verify DB entities created atomically
        db_session.expire_all()
        match = db_session.get(Match, match_id)
        assert match is not None
        assert match.lost_post_id == UUID(src_id)
        assert match.found_post_id == UUID(cand_id)
        assert match.status == "active"

        conv = db_session.get(Conversation, conversation_id)
        assert conv is not None
        assert conv.match_id == match_id
        assert conv.status == "active"

        # Verify initial system message was created
        messages = db_session.query(Message).filter(Message.conversation_id == conversation_id).all()
        assert len(messages) == 1
        assert messages[0].message_type == "system"
        assert "Cuộc trò chuyện" in messages[0].body

        # Verify notification for the candidate owner was created
        notif = db_session.query(Notification).filter(Notification.recipient_user_id == match.found_post.owner_user_id).first()
        assert notif is not None
        assert notif.notification_type == "match_started"
        assert notif.entity_type == "conversation"
        assert notif.entity_id == conversation_id
        assert "match_id" in notif.metadata_json

        # Verify audit log was created
        audit = db_session.query(AuditLog).filter(AuditLog.entity_id == match_id).first()
        assert audit is not None
        assert audit.action == "start_matching"
        assert audit.entity_type == "match"

        # Verify candidate user_action updated
        cand_obj = db_session.get(MatchCandidate, UUID(candidates[0]["id"]))
        assert cand_obj.user_action == "started"

    def test_start_matching_duplicate_rejected(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        src_id = self._create_and_publish_post(client, owner_headers, post_type="lost", category="wallet")
        cand_id = self._create_and_publish_post(client, second_headers, post_type="found", category="wallet")

        run_res = client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        assert run_res.status_code == 200

        cand_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        candidates = cand_res.json()
        candidate_id = candidates[0]["id"]

        # First start succeeds
        res1 = client.post(f"/api/v1/match-candidates/{candidate_id}/start", headers=owner_headers)
        assert res1.status_code == 200

        # Second start for the same candidate / pair fails
        res2 = client.post(f"/api/v1/match-candidates/{candidate_id}/start", headers=owner_headers)
        assert res2.status_code == 400
        assert res2.json()["error_code"] == "duplicate_active_match"

    def test_start_matching_rolls_back_on_mid_transaction_failure(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
        monkeypatch,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        src_id = self._create_and_publish_post(client, owner_headers, post_type="lost", category="wallet")
        cand_id = self._create_and_publish_post(client, second_headers, post_type="found", category="wallet")

        run_res = client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        assert run_res.status_code == 200

        cand_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        candidate_id = UUID(cand_res.json()[0]["id"])

        source_post = db_session.get(Post, UUID(src_id))
        current_user = db_session.get(User, source_post.owner_user_id)

        def forced_audit_failure(*args, **kwargs):
            raise RuntimeError("forced audit failure")

        monkeypatch.setattr(
            MatchService,
            "_build_match_started_audit_log",
            staticmethod(forced_audit_failure),
        )

        with pytest.raises(RuntimeError, match="forced audit failure"):
            MatchService.start_match(db_session, candidate_id, current_user)

        db_session.expire_all()

        pair_matches = (
            db_session.query(Match)
            .filter(
                Match.lost_post_id == UUID(src_id),
                Match.found_post_id == UUID(cand_id),
            )
            .all()
        )
        assert pair_matches == []
        assert db_session.query(Conversation).count() == 0
        assert db_session.query(Message).count() == 0
        assert db_session.query(Notification).count() == 0
        assert (
            db_session.query(AuditLog)
            .filter(
                AuditLog.entity_type == "match",
                AuditLog.action == "start_matching",
            )
            .count()
            == 0
        )

        refreshed_candidate = db_session.get(MatchCandidate, candidate_id)
        assert refreshed_candidate.user_action is None

    def test_historical_non_active_match_does_not_block_new_active_match(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        src_id = self._create_and_publish_post(client, owner_headers, post_type="lost", category="wallet")
        cand_id = self._create_and_publish_post(client, second_headers, post_type="found", category="wallet")

        run_res = client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        assert run_res.status_code == 200

        cand_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        candidate_id = cand_res.json()[0]["id"]

        first_res = client.post(f"/api/v1/match-candidates/{candidate_id}/start", headers=owner_headers)
        assert first_res.status_code == 200
        first_match_id = UUID(first_res.json()["match_id"])

        first_match = db_session.get(Match, first_match_id)
        first_match.status = "cancelled"
        first_match.resolved_at = datetime.now(timezone.utc)
        db_session.add(first_match)
        db_session.commit()

        second_res = client.post(f"/api/v1/match-candidates/{candidate_id}/start", headers=owner_headers)
        assert second_res.status_code == 200
        second_match_id = UUID(second_res.json()["match_id"])
        assert second_match_id != first_match_id

        db_session.expire_all()
        pair_matches = (
            db_session.query(Match)
            .filter(
                Match.lost_post_id == UUID(src_id),
                Match.found_post_id == UUID(cand_id),
            )
            .order_by(Match.created_at.asc())
            .all()
        )
        assert len(pair_matches) == 2
        assert pair_matches[0].status == "cancelled"
        assert pair_matches[1].status == "active"
        assert sum(1 for match in pair_matches if match.status == "active") == 1

    def test_start_matching_invalid_candidate_rejected(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        # Try starting with a random candidate id
        res = client.post(f"/api/v1/match-candidates/{uuid4()}/start", headers=owner_headers)
        assert res.status_code == 404

        # Non-owner starting candidate rejected
        src_id = self._create_and_publish_post(client, owner_headers, post_type="lost", category="wallet")
        self._create_and_publish_post(client, second_headers, post_type="found", category="wallet")

        client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        cand_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        candidate_id = cand_res.json()[0]["id"]

        # Second user tries to start it (Forbidden, because second user is not owner of source_post)
        res_other = client.post(f"/api/v1/match-candidates/{candidate_id}/start", headers=second_headers)
        assert res_other.status_code == 403

    def test_start_matching_stale_candidate_rejected(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        src_id = self._create_and_publish_post(client, owner_headers, post_type="lost", category="wallet")
        cand_id = self._create_and_publish_post(client, second_headers, post_type="found", category="wallet")

        client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        cand_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        candidate_id = cand_res.json()[0]["id"]

        # Deactivate candidate post (e.g., owner resolves it)
        cand_post = db_session.get(Post, UUID(cand_id))
        cand_post.status = PostStatus.RETURNED
        db_session.add(cand_post)
        db_session.commit()

        # Start matching should fail because one of the posts is not active
        res = client.post(f"/api/v1/match-candidates/{candidate_id}/start", headers=owner_headers)
        assert res.status_code == 400
        assert res.json()["error_code"] == "post_not_active"

    def test_conversation_access_control(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        get_or_create_third_user_headers,
        db_session,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()
        third_headers = get_or_create_third_user_headers()

        src_id = self._create_and_publish_post(client, owner_headers, post_type="lost", category="wallet")
        cand_id = self._create_and_publish_post(client, second_headers, post_type="found", category="wallet")

        client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        cand_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        candidate_id = cand_res.json()[0]["id"]

        start_res = client.post(f"/api/v1/match-candidates/{candidate_id}/start", headers=owner_headers)
        assert start_res.status_code == 200
        conv_id = start_res.json()["conversation_id"]

        # 1. Owner can list and view conversation detail
        list_res = client.get("/api/v1/conversations", headers=owner_headers)
        assert list_res.status_code == 200
        conv_ids = [c["id"] for c in list_res.json()]
        assert conv_id in conv_ids

        detail_res = client.get(f"/api/v1/conversations/{conv_id}", headers=owner_headers)
        assert detail_res.status_code == 200
        detail_data = detail_res.json()
        assert detail_data["lost_post"]["id"] == src_id
        assert detail_data["found_post"]["id"] == cand_id

        # 2. Second user (participant) can list and view conversation detail
        list_res_second = client.get("/api/v1/conversations", headers=second_headers)
        assert list_res_second.status_code == 200
        assert conv_id in [c["id"] for c in list_res_second.json()]

        detail_res_second = client.get(f"/api/v1/conversations/{conv_id}", headers=second_headers)
        assert detail_res_second.status_code == 200

        # 3. Third user (non-participant) cannot view conversation detail (403)
        detail_res_third = client.get(f"/api/v1/conversations/{conv_id}", headers=third_headers)
        assert detail_res_third.status_code == 403

        # 4. Unauthenticated cannot view (401)
        detail_res_unauth = client.get(f"/api/v1/conversations/{conv_id}")
        assert detail_res_unauth.status_code == 401

    def test_text_chat_and_notification(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        get_or_create_third_user_headers,
        db_session,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()
        third_headers = get_or_create_third_user_headers()

        src_id = self._create_and_publish_post(client, owner_headers, post_type="lost", category="wallet")
        cand_id = self._create_and_publish_post(client, second_headers, post_type="found", category="wallet")

        client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        cand_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        candidate_id = cand_res.json()[0]["id"]

        start_res = client.post(f"/api/v1/match-candidates/{candidate_id}/start", headers=owner_headers)
        conv_id = start_res.json()["conversation_id"]

        # Send text message from owner to second user
        msg_payload = {"body": "Xin chào, mình muốn xác nhận chiếc ví."}
        msg_res = client.post(f"/api/v1/conversations/{conv_id}/messages", json=msg_payload, headers=owner_headers)
        assert msg_res.status_code == 201
        msg_data = msg_res.json()
        assert msg_data["body"] == msg_payload["body"]
        assert msg_data["message_type"] == "text"
        assert msg_data["sender_user_id"] is not None

        # Verify notification was generated for the recipient (second user)
        notif_res = client.get("/api/v1/notifications", headers=second_headers)
        assert notif_res.status_code == 200
        notifications = notif_res.json()
        new_msg_notif = next(n for n in notifications if n["notification_type"] == "new_message")
        assert new_msg_notif["entity_id"] == conv_id

        # Polling: fetch messages after a timestamp
        messages_res = client.get(f"/api/v1/conversations/{conv_id}/messages", headers=owner_headers)
        assert messages_res.status_code == 200
        assert len(messages_res.json()) == 2  # 1 system + 1 text message

        # Reject empty message or message too long
        res_empty = client.post(f"/api/v1/conversations/{conv_id}/messages", json={"body": ""}, headers=owner_headers)
        assert res_empty.status_code == 422 or res_empty.status_code == 400

        res_long = client.post(f"/api/v1/conversations/{conv_id}/messages", json={"body": "A" * 2001}, headers=owner_headers)
        assert res_long.status_code == 422 or res_long.status_code == 400

        # Non-participant trying to send message (Forbidden)
        res_third = client.post(f"/api/v1/conversations/{conv_id}/messages", json={"body": "Hacker"}, headers=third_headers)
        assert res_third.status_code == 403

    def test_notifications_unread_and_mark_read(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        src_id = self._create_and_publish_post(client, owner_headers, post_type="lost", category="wallet")
        cand_id = self._create_and_publish_post(client, second_headers, post_type="found", category="wallet")

        client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        cand_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        candidate_id = cand_res.json()[0]["id"]

        client.post(f"/api/v1/match-candidates/{candidate_id}/start", headers=owner_headers)

        # Get unread count for second user
        count_res = client.get("/api/v1/notifications/unread-count", headers=second_headers)
        assert count_res.status_code == 200
        unread_count = count_res.json()["unread_count"]
        assert unread_count >= 1

        # Get list of notifications
        list_res = client.get("/api/v1/notifications", headers=second_headers)
        notifications = list_res.json()
        notif_id = notifications[0]["id"]

        # Mark read (owner-only check)
        # Attempt to mark read by owner_headers (not recipient) - Forbidden
        res_bad_read = client.post(f"/api/v1/notifications/{notif_id}/read", headers=owner_headers)
        assert res_bad_read.status_code == 403

        # Mark read by second_headers (recipient) - Success
        res_read = client.post(f"/api/v1/notifications/{notif_id}/read", headers=second_headers)
        assert res_read.status_code == 200
        assert res_read.json()["read_at"] is not None

        # Verify unread count decreased
        count_res2 = client.get("/api/v1/notifications/unread-count", headers=second_headers)
        assert count_res2.json()["unread_count"] == unread_count - 1

    def test_privacy_regression_pii_masked(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        # Source post contains raw PII in private fields
        src_id = self._create_and_publish_post(
            client,
            owner_headers,
            description="Lost my wallet",
            location="Library C",
            private_identifying_info=f"Owner: {RAW_NAME}, MSSV: {RAW_STUDENT_ID}, Phone: {RAW_PHONE}",
            raw_form_json_private={"student_id": RAW_STUDENT_ID, "email": RAW_EMAIL, "license": RAW_LICENSE}
        )

        cand_id = self._create_and_publish_post(
            client,
            second_headers,
            post_type="found",
            category="wallet",
            description="Found a wallet near parking lot",
            location="Parking lot",
            private_identifying_info=f"Owner: {RAW_NAME}",
            raw_form_json_private={"email": RAW_EMAIL}
        )

        client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        cand_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        candidate_id = cand_res.json()[0]["id"]

        start_res = client.post(f"/api/v1/match-candidates/{candidate_id}/start", headers=owner_headers)
        assert start_res.status_code == 200
        conv_id = start_res.json()["conversation_id"]

        # Fetch conversation detail
        conv_res = client.get(f"/api/v1/conversations/{conv_id}", headers=owner_headers)
        assert conv_res.status_code == 200
        conv_body = conv_res.text

        # Fetch notifications
        notif_res = client.get("/api/v1/notifications", headers=second_headers)
        assert notif_res.status_code == 200
        notif_body = notif_res.text

        # Verify no raw PII leaks in responses
        pii_samples = [RAW_NAME, RAW_PHONE, RAW_STUDENT_ID, RAW_EMAIL, RAW_LICENSE]
        for pii in pii_samples:
            assert pii not in conv_body
            assert pii not in notif_body
