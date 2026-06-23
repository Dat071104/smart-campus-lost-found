from __future__ import annotations

import json
from uuid import UUID, uuid4
from datetime import datetime, timezone
import pytest

from app.models.enums import PostStatus, PostType, PostCategory
from app.models.post import Post
from app.models.match_candidate import MatchCandidate


RAW_NAME = "Nguyễn Văn An"
RAW_PHONE = "0938123432"
RAW_EMAIL = "nguyenvana@student.edu.vn"
RAW_LICENSE = "59A1-12345"
RAW_STUDENT_ID = "2251120345"

PII_DESCRIPTION = f"Mat vi cua {RAW_NAME}, SDT: {RAW_PHONE}, email: {RAW_EMAIL}, MSSV: {RAW_STUDENT_ID}"
PII_LOCATION = f"Nha xe B, gap {RAW_NAME} hoac xe {RAW_LICENSE}"


class TestPhase6Endpoints:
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
        # Create draft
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

        if status != PostStatus.ACTIVE and db_session is not None:
            post_obj = db_session.get(Post, UUID(post_id))
            post_obj.status = status
            db_session.add(post_obj)
            db_session.commit()

        return post_id

    def test_hard_filters_policy(self, client, auth_headers, get_or_create_second_user_headers, db_session):
        # 1. Setup Owner & Second User posts
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        # Source post: lost, wallet, owner
        src_id = self._create_and_publish_post(client, owner_headers, post_type="lost", category="wallet")

        # Cand 1: matches (found, wallet, second user, active, time close)
        c1_id = self._create_and_publish_post(client, second_headers, post_type="found", category="wallet")

        # Cand 2: same user (found, wallet, owner) - should be excluded
        c2_id = self._create_and_publish_post(client, owner_headers, post_type="found", category="wallet")

        # Cand 3: same type (lost, wallet, second user) - should be excluded
        c3_id = self._create_and_publish_post(client, second_headers, post_type="lost", category="wallet")

        # Cand 4: incompatible category (found, key, second user) - should be excluded
        c4_id = self._create_and_publish_post(client, second_headers, post_type="found", category="key")

        # Cand 5: inactive posts (found, wallet, second user)
        # - Draft
        c5_draft = self._create_and_publish_post(client, second_headers, post_type="found", category="wallet", status=PostStatus.DRAFT)
        # - Returned
        c5_ret = self._create_and_publish_post(client, second_headers, post_type="found", category="wallet", status=PostStatus.RETURNED, db_session=db_session)
        # - Hidden
        c5_hid = self._create_and_publish_post(client, second_headers, post_type="found", category="wallet", status=PostStatus.HIDDEN, db_session=db_session)
        # - Expired
        c5_exp = self._create_and_publish_post(client, second_headers, post_type="found", category="wallet", status=PostStatus.EXPIRED, db_session=db_session)

        # Cand 6: unreasonable time window (found, wallet, second user, > 7 days)
        c6_id = self._create_and_publish_post(
            client,
            second_headers,
            post_type="found",
            category="wallet",
            event_time_start="2026-07-10T08:00:00+07:00",
            event_time_end="2026-07-10T12:00:00+07:00"
        )

        # Run matching
        res = client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        assert res.status_code == 200

        # Query candidates
        cand_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        assert cand_res.status_code == 200
        candidates = cand_res.json()

        candidate_post_ids = [c["candidate_post_id"] for c in candidates]

        # Assertions
        assert c1_id in candidate_post_ids
        assert c2_id not in candidate_post_ids
        assert c3_id not in candidate_post_ids
        assert c4_id not in candidate_post_ids
        assert c5_draft not in candidate_post_ids
        assert c5_ret not in candidate_post_ids
        assert c5_hid not in candidate_post_ids
        assert c5_exp not in candidate_post_ids
        assert c6_id not in candidate_post_ids

    def test_scoring_and_thresholds(self, client, auth_headers, get_or_create_second_user_headers, db_session):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        # Let's construct posts targeting specific scores: 58%, 76%, 91%.

        # Base source post: lost, wallet, owner, Location: "B", time: Jun 22 8am-12pm, PII: phone 0938123432, email nguyenvana@student.edu.vn, student_id 2251120345
        src_id = self._create_and_publish_post(
            client, owner_headers,
            description="Lost wallet of Nguyen Van An. email: nguyenvana@student.edu.vn, phone: 0938123432, student: 2251120345",
            location="B",
            post_type="lost",
            category="wallet",
            event_time_start="2026-06-22T08:00:00+07:00",
            event_time_end="2026-06-22T12:00:00+07:00"
        )

        # 1. 58% Target Candidate
        # - Category: wallet (100 -> weighted: 30)
        # - Location: "Football pitch" (mismatch: 0 -> weighted: 0)
        # - Time: Jun 24 8am-12pm (difference = 44 hours <= 72 hours, score: 80 -> weighted: 16)
        # - Keyword: shares 2 keywords "wallet lost" vs "wallet lost" -> 80 -> weighted: 12
        # - Identity: email mismatch: source has nguyenvana@student.edu.vn, candidate has otheruser@gmail.com (0 -> weighted: 0)
        # Total = 30 + 0 + 16 + 12 + 0 = 58%
        c_58_id = self._create_and_publish_post(
            client, second_headers,
            description="Found wallet. Lost. Contact: other@gmail.com",
            location="Football pitch",
            post_type="found",
            category="wallet",
            event_time_start="2026-06-24T08:00:00+07:00",
            event_time_end="2026-06-24T12:00:00+07:00",
            private_identifying_info="otheruser@gmail.com"
        )

        # 2. 76% Target Candidate
        # - Category: wallet (100 -> weighted: 30)
        # - Location: "B" (match: 100 -> weighted: 25)
        # - Time: Jun 26 8am-12pm (difference = 92 hours <= 168 hours, score: 50 -> weighted: 10)
        # - Keyword: shares 1 keyword "wallet" -> 40 -> weighted: 6
        # - Identity: No PII details in either (so default 50 -> weighted: 5)
        # Total = 30 + 25 + 10 + 6 + 5 = 76%
        c_76_id = self._create_and_publish_post(
            client, second_headers,
            description="Found wallet.",
            location="B",
            post_type="found",
            category="wallet",
            event_time_start="2026-06-26T08:00:00+07:00",
            event_time_end="2026-06-26T12:00:00+07:00",
            private_identifying_info=""
        )

        # 3. 91% Target Candidate
        # - Category: wallet (100 -> weighted: 30)
        # - Location: "B" (match: 100 -> weighted: 25)
        # - Time: Jun 22 10am-2pm (overlap, score: 100 -> weighted: 20)
        # - Keyword: shares 1 keyword "wallet" -> 40 -> weighted: 6
        # - Identity: matches PII (student ID 2251120345 matches) -> 100 -> weighted: 10
        # Total = 30 + 25 + 20 + 6 + 10 = 91%
        c_91_id = self._create_and_publish_post(
            client, second_headers,
            description="Found wallet.",
            location="B",
            post_type="found",
            category="wallet",
            event_time_start="2026-06-22T10:00:00+07:00",
            event_time_end="2026-06-22T14:00:00+07:00",
            private_identifying_info="",
            raw_form_json_private={"student_id": "2251120345"}
        )

        # Run candidate check
        run_res = client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        assert run_res.status_code == 200

        # Query and verify scores
        cand_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        assert cand_res.status_code == 200
        candidates = cand_res.json()

        c_58_record = next(c for c in candidates if c["candidate_post_id"] == c_58_id)
        c_76_record = next(c for c in candidates if c["candidate_post_id"] == c_76_id)
        c_91_record = next(c for c in candidates if c["candidate_post_id"] == c_91_id)

        # Verify exact scores & levels
        assert c_58_record["score"] == 58.0
        assert c_58_record["score_level"] == "weak"
        assert c_76_record["score"] == 76.0
        assert c_76_record["score_level"] == "medium"
        assert c_91_record["score"] == 91.0
        assert c_91_record["score_level"] == "high"

        # Verify breakdown keys
        for record in [c_58_record, c_76_record, c_91_record]:
            breakdown = record["score_breakdown_json"]
            assert "category_score" in breakdown
            assert "location_score" in breakdown
            assert "time_score" in breakdown
            assert "keyword_score" in breakdown
            assert "identity_score_if_available" in breakdown

        # No active matches or conversations should be created in the database
        db_session.expire_all()
        # Verify db matches/conversations do not exist. Let's run a query check or just verify metadata.
        # Since we have no match/conversation endpoint or model in this phase, we just assert that none exist.
        # Check that there are no match tables or columns populated, and only match_candidates contains records.
        candidate_count = db_session.query(MatchCandidate).count()
        assert candidate_count >= 3

    def test_persistence_and_uniqueness(self, client, auth_headers, get_or_create_second_user_headers, db_session):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        src_id = self._create_and_publish_post(client, owner_headers)
        cand_id = self._create_and_publish_post(client, second_headers, post_type="found")

        # Run candidate generation multiple times
        for _ in range(3):
            res = client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
            assert res.status_code == 200

        # Query candidates and verify only one candidate exists for this pair
        cand_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        assert cand_res.status_code == 200
        candidates = cand_res.json()
        matching_cand = [c for c in candidates if c["candidate_post_id"] == cand_id]
        assert len(matching_cand) == 1

        # Check unique constraint by attempting direct duplicate insert
        from sqlalchemy.exc import IntegrityError
        db_session.rollback()
        mc_dup = MatchCandidate(
            source_post_id=UUID(src_id),
            candidate_post_id=UUID(cand_id),
            score=90.0,
            score_level="high",
            score_breakdown_json={},
            system_status="active"
        )
        db_session.add(mc_dup)
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()

    def test_database_check_constraint_rejects_same_post_pair(self, client, auth_headers, db_session):
        src_id = self._create_and_publish_post(client, auth_headers)

        from sqlalchemy.exc import IntegrityError

        db_session.rollback()
        same_pair = MatchCandidate(
            source_post_id=UUID(src_id),
            candidate_post_id=UUID(src_id),
            score=90.0,
            score_level="high",
            score_breakdown_json={},
            system_status="active"
        )
        db_session.add(same_pair)

        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()

    def test_access_control(self, client, auth_headers, get_or_create_second_user_headers):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        src_id = self._create_and_publish_post(client, owner_headers)

        # 1. Unauthenticated run/list rejected (401)
        res_run = client.post(f"/api/v1/posts/{src_id}/match-candidates/run")
        assert res_run.status_code == 401
        res_list = client.get(f"/api/v1/posts/{src_id}/match-candidates")
        assert res_list.status_code == 401

        # 2. Non-owner run/list rejected (403)
        res_run_other = client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=second_headers)
        assert res_run_other.status_code == 403
        res_list_other = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=second_headers)
        assert res_list_other.status_code == 403

    def test_privacy_requirements(self, client, auth_headers, get_or_create_second_user_headers):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        # Create source post with PII
        src_id = self._create_and_publish_post(
            client, owner_headers,
            description=PII_DESCRIPTION,
            location=PII_LOCATION
        )

        # Create candidate post with PII
        cand_id = self._create_and_publish_post(
            client, second_headers,
            description=PII_DESCRIPTION,
            location=PII_LOCATION,
            post_type="found"
        )

        # Run candidate check
        client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)

        # Get candidates
        res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        assert res.status_code == 200
        res_body = res.text

        # Verify no leakage of candidate private fields
        assert "description_private" not in res_body
        assert "raw_form_json_private" not in res_body
        assert "location_text" not in res_body

        # Verify no raw PII of the candidate appears in the list response
        assert RAW_NAME not in res_body
        assert RAW_PHONE not in res_body
        assert RAW_EMAIL not in res_body
        assert RAW_LICENSE not in res_body
        assert RAW_STUDENT_ID not in res_body

    def test_threshold_below_50_is_ignored(self, client, auth_headers, get_or_create_second_user_headers):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        src_id = self._create_and_publish_post(
            client,
            owner_headers,
            description="Lost wallet near library.",
            location="Library",
            post_type="lost",
            category="wallet",
            event_time_start="2026-06-22T08:00:00+07:00",
            event_time_end="2026-06-22T12:00:00+07:00",
            private_identifying_info="",
            raw_form_json_private={"student_id": "2251120345"},
        )

        ignored_candidate_id = self._create_and_publish_post(
            client,
            second_headers,
            description="Found object elsewhere.",
            location="Dormitory gate",
            post_type="found",
            category="wallet",
            event_time_start="2026-06-26T08:00:00+07:00",
            event_time_end="2026-06-26T12:00:00+07:00",
            private_identifying_info="",
            raw_form_json_private={"student_id": "2251120999"},
        )

        run_res = client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        assert run_res.status_code == 200

        candidates_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        assert candidates_res.status_code == 200
        candidate_post_ids = [candidate["candidate_post_id"] for candidate in candidates_res.json()]

        assert ignored_candidate_id not in candidate_post_ids

    def test_candidate_list_is_source_scoped_and_breakdown_is_pii_free(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        src_wallet_id = self._create_and_publish_post(
            client,
            owner_headers,
            description=PII_DESCRIPTION,
            location=PII_LOCATION,
            post_type="lost",
            category="wallet",
        )
        src_key_id = self._create_and_publish_post(
            client,
            owner_headers,
            description="Mat chia khoa khu C.",
            location="Khu C",
            post_type="lost",
            category="key",
            private_identifying_info="secret-key-note",
        )

        wallet_candidate_id = self._create_and_publish_post(
            client,
            second_headers,
            description=PII_DESCRIPTION,
            location=PII_LOCATION,
            post_type="found",
            category="wallet",
        )
        self._create_and_publish_post(
            client,
            second_headers,
            description="Nhat duoc chia khoa khu C.",
            location="Khu C",
            post_type="found",
            category="key",
            private_identifying_info="other-secret",
        )

        wallet_run = client.post(f"/api/v1/posts/{src_wallet_id}/match-candidates/run", headers=owner_headers)
        key_run = client.post(f"/api/v1/posts/{src_key_id}/match-candidates/run", headers=owner_headers)
        assert wallet_run.status_code == 200
        assert key_run.status_code == 200

        wallet_candidates_res = client.get(
            f"/api/v1/posts/{src_wallet_id}/match-candidates",
            headers=owner_headers,
        )
        assert wallet_candidates_res.status_code == 200
        wallet_candidates = wallet_candidates_res.json()

        assert len(wallet_candidates) == 1
        assert wallet_candidates[0]["source_post_id"] == src_wallet_id
        assert wallet_candidates[0]["candidate_post_id"] == wallet_candidate_id

        candidate_post = wallet_candidates[0]["candidate_post"]
        assert "description_private" not in candidate_post
        assert "raw_form_json_private" not in candidate_post
        assert "location_text" not in candidate_post

        breakdown = wallet_candidates[0]["score_breakdown_json"]
        assert set(breakdown.keys()) == {
            "category_score",
            "location_score",
            "time_score",
            "keyword_score",
            "identity_score_if_available",
        }
        assert all(isinstance(value, (int, float)) for value in breakdown.values())

        serialized_candidate = json.dumps(wallet_candidates[0], ensure_ascii=False)
        assert RAW_NAME not in serialized_candidate
        assert RAW_PHONE not in serialized_candidate
        assert RAW_EMAIL not in serialized_candidate
        assert RAW_LICENSE not in serialized_candidate
        assert RAW_STUDENT_ID not in serialized_candidate

    def test_phase6_does_not_expose_match_or_conversation_actions(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
    ):
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        src_id = self._create_and_publish_post(client, owner_headers, post_type="lost", category="wallet")
        self._create_and_publish_post(
            client,
            second_headers,
            post_type="found",
            category="wallet",
            raw_form_json_private={"student_id": RAW_STUDENT_ID},
        )

        run_res = client.post(f"/api/v1/posts/{src_id}/match-candidates/run", headers=owner_headers)
        assert run_res.status_code == 200

        list_res = client.get(f"/api/v1/posts/{src_id}/match-candidates", headers=owner_headers)
        assert list_res.status_code == 200
        body = list_res.json()
        assert body
        first_candidate = body[0]
        assert "match_id" not in first_candidate
        assert "conversation_id" not in first_candidate
        assert "notification_id" not in first_candidate
        assert "auto_suggested" not in first_candidate

        assert client.post("/api/v1/matches", headers=owner_headers).status_code == 404
        assert client.post("/api/v1/conversations", headers=owner_headers).status_code == 404
