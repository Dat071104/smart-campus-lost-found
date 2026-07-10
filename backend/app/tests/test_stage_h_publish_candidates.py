"""Stage H1: automatic post-publish candidate generation.

Invariants under test:
- Publish triggers exactly one automatic candidate-generation attempt.
- Candidate-generation failure leaves the post published and the response successful.
- Uniqueness/idempotency still prevents duplicate candidate rows.
- No self-match; only opposite-type eligible candidates.
- Candidate output remains public-safe (private proof never leaks).
- Automatic candidate generation creates no Match, Conversation, Notification,
  resolution, or chat.
- Existing manual candidate controls do not regress.
"""

from __future__ import annotations

from uuid import UUID

import pytest

from app.models.conversation import Conversation
from app.models.match import Match
from app.models.match_candidate import MatchCandidate
from app.models.notification import Notification
from app.models.post import Post
from app.services.matching import MatchingService

RAW_PRIVATE = "Secret proof 0901234567 student 2251120345"
RAW_DESCRIPTION = "Brown leather wallet with campus sticker near library."
RAW_LOCATION = "Library 1st floor"


def _create_draft(client, headers, **overrides) -> str:
    payload = {
        "post_type": "lost",
        "category": "wallet",
        "description": RAW_DESCRIPTION,
        "location_text": RAW_LOCATION,
        "event_time_start": "2026-06-22T08:00:00+07:00",
        "event_time_end": "2026-06-22T12:00:00+07:00",
        "private_identifying_info": RAW_PRIVATE,
        "raw_form_json_private": {"secret": "never-public"},
    }
    payload.update(overrides)
    res = client.post("/api/v1/posts/drafts", json=payload, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _preview_token(client, headers, draft_id: str) -> str:
    res = client.post(f"/api/v1/posts/drafts/{draft_id}/preview", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()["preview_token"]


def _publish(client, headers, draft_id: str, preview_token: str | None = None):
    token = preview_token or _preview_token(client, headers, draft_id)
    return client.post(
        f"/api/v1/posts/drafts/{draft_id}/publish",
        json={"confirm": True, "preview_token": token},
        headers=headers,
    )


def _create_and_publish(client, headers, **overrides) -> str:
    draft_id = _create_draft(client, headers, **overrides)
    res = _publish(client, headers, draft_id)
    assert res.status_code == 200, res.text
    return draft_id


class TestStageH1PublishCandidateGeneration:
    def test_publish_triggers_automatic_candidate_generation(
        self, client, auth_headers, get_or_create_second_user_headers, db_session
    ):
        second_headers = get_or_create_second_user_headers()
        found_id = _create_and_publish(
            client,
            second_headers,
            post_type="found",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
        )
        lost_id = _create_and_publish(
            client,
            auth_headers,
            post_type="lost",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
        )

        # No manual /match-candidates/run — H1 must have created the pair.
        candidates = (
            db_session.query(MatchCandidate)
            .filter(MatchCandidate.source_post_id == UUID(lost_id))
            .all()
        )
        assert len(candidates) >= 1
        assert any(str(c.candidate_post_id) == found_id for c in candidates)

        # List API also reflects auto-generated candidates.
        list_res = client.get(
            f"/api/v1/posts/{lost_id}/match-candidates",
            headers=auth_headers,
        )
        assert list_res.status_code == 200
        listed = list_res.json()
        assert any(c["candidate_post_id"] == found_id for c in listed)

    def test_publish_calls_candidate_generation_exactly_once(
        self, client, auth_headers, monkeypatch
    ):
        calls: list[str] = []
        original = MatchingService.run_candidate_generation

        def tracking_run(db, source_post):
            calls.append(str(source_post.id))
            return original(db, source_post)

        monkeypatch.setattr(
            MatchingService, "run_candidate_generation", staticmethod(tracking_run)
        )

        draft_id = _create_draft(client, auth_headers)
        res = _publish(client, auth_headers, draft_id)
        assert res.status_code == 200
        assert calls == [draft_id]

    def test_candidate_generation_failure_does_not_fail_publish(
        self, client, auth_headers, db_session, monkeypatch
    ):
        def boom(db, source_post):
            raise RuntimeError("forced matching failure for Stage H1")

        monkeypatch.setattr(
            MatchingService, "run_candidate_generation", staticmethod(boom)
        )

        draft_id = _create_draft(client, auth_headers)
        res = _publish(client, auth_headers, draft_id)
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["status"] == "active"
        assert body["id"] == draft_id
        # Public contract fields still present; private fields absent.
        assert "title_public" in body
        assert "private_identifying_info" not in body
        assert "raw_form_json_private" not in body
        assert "description_private" not in body

        post = db_session.get(Post, UUID(draft_id))
        assert post is not None
        assert post.status.value == "active"

    def test_auto_then_manual_run_is_idempotent(
        self, client, auth_headers, get_or_create_second_user_headers, db_session
    ):
        second_headers = get_or_create_second_user_headers()
        found_id = _create_and_publish(
            client,
            second_headers,
            post_type="found",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
        )
        lost_id = _create_and_publish(
            client,
            auth_headers,
            post_type="lost",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
        )

        # Manual control still works and must not create duplicates.
        for _ in range(2):
            run_res = client.post(
                f"/api/v1/posts/{lost_id}/match-candidates/run",
                headers=auth_headers,
            )
            assert run_res.status_code == 200

        rows = (
            db_session.query(MatchCandidate)
            .filter(
                MatchCandidate.source_post_id == UUID(lost_id),
                MatchCandidate.candidate_post_id == UUID(found_id),
            )
            .all()
        )
        assert len(rows) == 1

    def test_no_self_match_and_only_opposite_type(
        self, client, auth_headers, get_or_create_second_user_headers, db_session
    ):
        second_headers = get_or_create_second_user_headers()

        # Same-owner opposite-type post must not become a candidate for self.
        owner_found_id = _create_and_publish(
            client,
            auth_headers,
            post_type="found",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
        )
        # Same-type other-user post must not become a candidate.
        other_lost_id = _create_and_publish(
            client,
            second_headers,
            post_type="lost",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
        )
        # Eligible opposite-type other-user post.
        other_found_id = _create_and_publish(
            client,
            second_headers,
            post_type="found",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
        )

        source_lost_id = _create_and_publish(
            client,
            auth_headers,
            post_type="lost",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
        )

        candidates = (
            db_session.query(MatchCandidate)
            .filter(MatchCandidate.source_post_id == UUID(source_lost_id))
            .all()
        )
        candidate_ids = {str(c.candidate_post_id) for c in candidates}
        assert owner_found_id not in candidate_ids
        assert other_lost_id not in candidate_ids
        assert other_found_id in candidate_ids

    def test_candidate_output_is_public_safe(
        self, client, auth_headers, get_or_create_second_user_headers
    ):
        second_headers = get_or_create_second_user_headers()
        _create_and_publish(
            client,
            second_headers,
            post_type="found",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
            private_identifying_info=RAW_PRIVATE,
            raw_form_json_private={"secret": "hidden"},
        )
        lost_id = _create_and_publish(
            client,
            auth_headers,
            post_type="lost",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
            private_identifying_info=RAW_PRIVATE,
        )

        list_res = client.get(
            f"/api/v1/posts/{lost_id}/match-candidates",
            headers=auth_headers,
        )
        assert list_res.status_code == 200
        payload_text = list_res.text
        assert RAW_PRIVATE not in payload_text
        assert "never-public" not in payload_text
        assert "private_identifying_info" not in payload_text
        assert "raw_form_json_private" not in payload_text
        assert "description_private" not in payload_text
        assert "0901234567" not in payload_text
        assert "2251120345" not in payload_text

    def test_auto_generation_creates_no_match_conversation_or_notification(
        self, client, auth_headers, get_or_create_second_user_headers, db_session
    ):
        second_headers = get_or_create_second_user_headers()
        _create_and_publish(
            client,
            second_headers,
            post_type="found",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
        )
        lost_id = _create_and_publish(
            client,
            auth_headers,
            post_type="lost",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
        )

        assert db_session.query(MatchCandidate).filter(
            MatchCandidate.source_post_id == UUID(lost_id)
        ).count() >= 1
        assert db_session.query(Match).count() == 0
        assert db_session.query(Conversation).count() == 0
        assert db_session.query(Notification).count() == 0

    def test_manual_candidate_run_still_works(
        self, client, auth_headers, get_or_create_second_user_headers
    ):
        """Manual My Posts control remains available after H1."""
        second_headers = get_or_create_second_user_headers()
        # Publish source first (no opposite yet → zero candidates).
        lost_id = _create_and_publish(
            client,
            auth_headers,
            post_type="lost",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
        )
        # Opposite appears later; owner re-runs manual scan.
        found_id = _create_and_publish(
            client,
            second_headers,
            post_type="found",
            category="wallet",
            description=RAW_DESCRIPTION,
            location_text=RAW_LOCATION,
        )
        # Found-side auto scan may have created source=found → candidate=lost.
        # Owner still uses manual control from the lost post.
        run_res = client.post(
            f"/api/v1/posts/{lost_id}/match-candidates/run",
            headers=auth_headers,
        )
        assert run_res.status_code == 200
        assert "count" in run_res.json()

        list_res = client.get(
            f"/api/v1/posts/{lost_id}/match-candidates",
            headers=auth_headers,
        )
        assert list_res.status_code == 200
        assert any(c["candidate_post_id"] == found_id for c in list_res.json())
