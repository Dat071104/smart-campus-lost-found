from __future__ import annotations

import pytest
from uuid import UUID, uuid4
from sqlalchemy.exc import IntegrityError

from app.models.enums import PostStatus, PostType
from app.models.post import Post
from app.models.match import Match
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.notification import Notification
from app.models.audit_log import AuditLog
from app.models.match_confirmation import MatchConfirmation
from app.models.match_candidate import MatchCandidate
from app.models.user import User
from app.services.matches import MatchService


class TestPhase8Confirmations:
    def _create_and_publish_post(
        self,
        client,
        auth_headers,
        post_type="lost",
        category="wallet",
    ) -> str:
        payload = {
            "post_type": post_type,
            "category": category,
            "description": f"Test description for {post_type} post",
            "location_text": "Test location",
            "event_time_start": "2026-06-22T08:00:00+07:00",
            "event_time_end": "2026-06-22T12:00:00+07:00",
            "private_identifying_info": "Sensitive PII: Nguyễn Văn An, MSSV: 2251120345, Phone: 0938123432",
            "raw_form_json_private": {"secret": "secret value"},
        }
        res = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert res.status_code == 201
        post_id = res.json()["id"]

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

    def _setup_active_match(
        self,
        client,
        owner_headers,
        second_headers,
    ) -> tuple[str, str, str, str]:
        # Create lost and found posts
        lost_id = self._create_and_publish_post(client, owner_headers, post_type="lost")
        found_id = self._create_and_publish_post(client, second_headers, post_type="found")

        # Run matching
        run_res = client.post(f"/api/v1/posts/{lost_id}/match-candidates/run", headers=owner_headers)
        assert run_res.status_code == 200

        cand_res = client.get(f"/api/v1/posts/{lost_id}/match-candidates", headers=owner_headers)
        candidates = cand_res.json()
        assert len(candidates) > 0
        cand_id = candidates[0]["id"]

        # Start match
        start_res = client.post(f"/api/v1/match-candidates/{cand_id}/start", headers=owner_headers)
        assert start_res.status_code == 200
        data = start_res.json()
        return data["match_id"], data["conversation_id"], lost_id, found_id

    def test_confirmation_access_control(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        get_or_create_third_user_headers,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()
        third_headers = get_or_create_third_user_headers()

        match_id, conv_id, _, _ = self._setup_active_match(client, owner_headers, second_headers)

        # 1. Unauthenticated gets 401
        res = client.get(f"/api/v1/matches/{match_id}/confirmations")
        assert res.status_code == 401
        res = client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "item_identity_confirmed"})
        assert res.status_code == 401

        # 2. Non-participant (third user) gets 403
        res = client.get(f"/api/v1/matches/{match_id}/confirmations", headers=third_headers)
        assert res.status_code == 403
        res = client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "item_identity_confirmed"}, headers=third_headers)
        assert res.status_code == 403

        # 3. Participants (owner and second) can get status
        res = client.get(f"/api/v1/matches/{match_id}/confirmations", headers=owner_headers)
        assert res.status_code == 200
        res = client.get(f"/api/v1/matches/{match_id}/confirmations", headers=second_headers)
        assert res.status_code == 200

        # 4. Invalid confirmation_type rejected
        res = client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "invalid_type"}, headers=owner_headers)
        assert res.status_code == 400
        assert res.json()["error_code"] == "invalid_confirmation_type"

    def test_dual_confirmation_rules_and_atomicity(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        match_id, conv_id, lost_id, found_id = self._setup_active_match(client, owner_headers, second_headers)

        # Let's verify initial states
        match = db_session.get(Match, UUID(match_id))
        assert match.status == "active"
        assert db_session.get(Post, UUID(lost_id)).status == PostStatus.ACTIVE
        assert db_session.get(Post, UUID(found_id)).status == PostStatus.ACTIVE

        # --- 1/4 confirmations (Owner confirms identity) ---
        res = client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "item_identity_confirmed"}, headers=owner_headers)
        assert res.status_code == 200
        assert res.json()["match_status"] == "active"
        db_session.expire_all()
        assert db_session.get(Match, UUID(match_id)).status == "active"

        # Check idempotency: submitting duplicate confirmation does not add new row
        confs_count_before = db_session.query(MatchConfirmation).count()
        res_dup = client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "item_identity_confirmed"}, headers=owner_headers)
        assert res_dup.status_code == 200
        assert db_session.query(MatchConfirmation).count() == confs_count_before

        # --- 2/4 confirmations (Second user confirms identity) ---
        res = client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "item_identity_confirmed"}, headers=second_headers)
        assert res.status_code == 200
        assert res.json()["match_status"] == "active"

        # --- 3/4 confirmations (Owner confirms handover) ---
        res = client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "handover_completed"}, headers=owner_headers)
        assert res.status_code == 200
        assert res.json()["match_status"] == "active"

        # Verify posts and conversation are still ACTIVE
        db_session.expire_all()
        assert db_session.get(Match, UUID(match_id)).status == "active"
        assert db_session.get(Conversation, UUID(conv_id)).status == "active"
        assert db_session.get(Post, UUID(lost_id)).status == PostStatus.ACTIVE
        assert db_session.get(Post, UUID(found_id)).status == PostStatus.ACTIVE

        # --- 4/4 confirmations (Second user confirms handover) ---
        res = client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "handover_completed"}, headers=second_headers)
        assert res.status_code == 200
        assert res.json()["match_status"] == "resolved"

        # Verify all changes happened atomically
        db_session.expire_all()
        assert db_session.get(Match, UUID(match_id)).status == "resolved"
        assert db_session.get(Conversation, UUID(conv_id)).status == "resolved"
        assert db_session.get(Post, UUID(lost_id)).status == PostStatus.RETURNED
        assert db_session.get(Post, UUID(found_id)).status == PostStatus.RETURNED

        # Verify public feed no longer returns the posts
        feed_res = client.get("/api/v1/posts")
        assert feed_res.status_code == 200
        feed_ids = [p["id"] for p in feed_res.json()["items"]]
        assert lost_id not in feed_ids
        assert found_id not in feed_ids

        # Verify system message was created inside the conversation
        messages = db_session.query(Message).filter(Message.conversation_id == UUID(conv_id)).all()
        # Initial system message + 3 event messages + 1 resolution system message
        assert len(messages) >= 3
        assert messages[-1].message_type == "system"
        assert "Xác nhận kép hoàn tất" in messages[-1].body

        # Verify notifications created for both users
        recipient_ids = [db_session.get(Post, UUID(lost_id)).owner_user_id, db_session.get(Post, UUID(found_id)).owner_user_id]
        for user_id in recipient_ids:
            notif = db_session.query(Notification).filter(
                Notification.recipient_user_id == user_id,
                Notification.notification_type == "match_resolved"
            ).first()
            assert notif is not None
            assert notif.entity_type == "match"
            assert notif.entity_id == UUID(match_id)

        # Verify audit logs created
        audit_resolve = db_session.query(AuditLog).filter(
            AuditLog.entity_id == UUID(match_id),
            AuditLog.action == "match_resolved"
        ).first()
        assert audit_resolve is not None

        # Verify message sending fails for resolved conversation
        msg_res = client.post(f"/api/v1/conversations/{conv_id}/messages", json={"body": "Hello after resolve"}, headers=owner_headers)
        assert msg_res.status_code == 400
        assert msg_res.json()["error_code"] == "conversation_closed"

    def test_atomicity_on_injected_failure(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
        monkeypatch,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        match_id, conv_id, lost_id, found_id = self._setup_active_match(client, owner_headers, second_headers)

        # Perform 3 confirmations
        client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "item_identity_confirmed"}, headers=owner_headers)
        client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "item_identity_confirmed"}, headers=second_headers)
        client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "handover_completed"}, headers=owner_headers)

        # Force a failure inside the transaction on the final confirmation step
        def forced_audit_failure(*args, **kwargs):
            raise RuntimeError("forced audit failure during resolution")

        # Monkeypatch AuditLog creation or commit
        original_add = db_session.add

        def fail_on_audit_log(obj):
            if isinstance(obj, AuditLog) and obj.action == "match_resolved":
                raise RuntimeError("forced audit failure during resolution")
            return original_add(obj)

        monkeypatch.setattr(db_session, "add", fail_on_audit_log)

        # 4th confirmation should fail and roll back completely
        with pytest.raises(RuntimeError, match="forced audit failure during resolution"):
            # Call service method directly to observe transaction boundary rollback
            post_obj = db_session.get(Post, UUID(lost_id))
            current_user = db_session.get(User, post_obj.owner_user_id) # owner of lost_post is other?
            # Wait, lost_post owner is auth_headers user, let's load second user to confirm
            second_post = db_session.get(Post, UUID(found_id))
            second_user = db_session.get(User, second_post.owner_user_id)
            MatchService.submit_confirmation(db_session, UUID(match_id), second_user, "handover_completed")

        db_session.expire_all()

        # Verify no partial state remains (match, conversation, posts remain active)
        assert db_session.get(Match, UUID(match_id)).status == "active"
        assert db_session.get(Conversation, UUID(conv_id)).status == "active"
        assert db_session.get(Post, UUID(lost_id)).status == PostStatus.ACTIVE
        assert db_session.get(Post, UUID(found_id)).status == PostStatus.ACTIVE

    def test_privacy_and_no_pii_leak(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        match_id, conv_id, lost_id, found_id = self._setup_active_match(client, owner_headers, second_headers)

        # Submit confirmations
        res_submit = client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "item_identity_confirmed"}, headers=owner_headers)
        assert res_submit.status_code == 200
        submit_text = res_submit.text

        # Get confirmations status
        res_get = client.get(f"/api/v1/matches/{match_id}/confirmations", headers=owner_headers)
        assert res_get.status_code == 200
        get_text = res_get.text

        # Verify no PII leak in confirmations endpoints
        pii_samples = ["Nguyễn Văn An", "0938123432", "2251120345", "nguyenvana@student.edu.vn", "59A1-12345"]
        for pii in pii_samples:
            assert pii not in submit_text
            assert pii not in get_text

        # Resolve completely
        client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "item_identity_confirmed"}, headers=second_headers)
        client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "handover_completed"}, headers=owner_headers)
        res_final = client.post(f"/api/v1/matches/{match_id}/confirmations", json={"confirmation_type": "handover_completed"}, headers=second_headers)
        assert res_final.status_code == 200

        # Verify system messages contain no PII
        messages = db_session.query(Message).filter(Message.conversation_id == UUID(conv_id)).all()
        for msg in messages:
            for pii in pii_samples:
                assert pii not in msg.body

        # Verify notifications contain no PII
        notifications = db_session.query(Notification).filter(Notification.entity_id == UUID(match_id)).all()
        for notif in notifications:
            for pii in pii_samples:
                assert pii not in notif.message_key
                assert pii not in str(notif.metadata_json)
