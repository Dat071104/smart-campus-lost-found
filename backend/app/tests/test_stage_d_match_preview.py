"""Stage D — deterministic match preview before draft creation.

Proves:
- authenticated preview scores active opposite-type posts
- hard filters / threshold policy reused (no match under 50)
- no MatchCandidate / Match / Post rows created by preview
- private fields are not accepted or returned
- unauthenticated access is rejected
"""

from __future__ import annotations

from uuid import UUID

from app.models.enums import PostStatus
from app.models.match import Match
from app.models.match_candidate import MatchCandidate
from app.models.post import Post


class TestStageDMatchPreview:
    def _create_and_publish_post(
        self,
        client,
        auth_headers,
        *,
        description="Brown leather wallet with campus sticker",
        location="Library A main floor",
        post_type="lost",
        category="wallet",
        event_time_start="2026-06-22T08:00:00+07:00",
        event_time_end="2026-06-22T12:00:00+07:00",
        private_identifying_info="Owner private note 0938123432",
        status=PostStatus.ACTIVE,
        db_session=None,
    ) -> str:
        payload = {
            "post_type": post_type,
            "category": category,
            "description": description,
            "location_text": location,
            "event_time_start": event_time_start,
            "event_time_end": event_time_end,
            "private_identifying_info": private_identifying_info,
        }
        res = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert res.status_code == 201, res.text
        post_id = res.json()["id"]

        if status == PostStatus.DRAFT:
            return post_id

        preview_res = client.post(
            f"/api/v1/posts/drafts/{post_id}/preview", headers=auth_headers
        )
        assert preview_res.status_code == 200, preview_res.text
        preview_token = preview_res.json()["preview_token"]

        publish_res = client.post(
            f"/api/v1/posts/drafts/{post_id}/publish",
            json={"confirm": True, "preview_token": preview_token},
            headers=auth_headers,
        )
        assert publish_res.status_code == 200, publish_res.text

        if status != PostStatus.ACTIVE and db_session is not None:
            post_obj = db_session.get(Post, UUID(post_id))
            post_obj.status = status
            db_session.add(post_obj)
            db_session.commit()

        return post_id

    def test_preview_returns_ranked_public_safe_match(
        self, client, auth_headers, get_or_create_second_user_headers, db_session
    ):
        owner = auth_headers
        second = get_or_create_second_user_headers()

        shared_desc = "Black leather wallet with blue campus card holder"
        shared_loc = "Gate B entrance"

        # Existing found post by another user (opposite of our lost search).
        found_id = self._create_and_publish_post(
            client,
            second,
            post_type="found",
            category="wallet",
            description=shared_desc,
            location=shared_loc,
        )
        # Same-type and same-user posts must not appear.
        self._create_and_publish_post(
            client,
            second,
            post_type="lost",
            category="wallet",
            description=shared_desc,
            location=shared_loc,
        )
        self._create_and_publish_post(
            client,
            owner,
            post_type="found",
            category="wallet",
            description=shared_desc,
            location=shared_loc,
        )

        mc_before = db_session.query(MatchCandidate).count()
        match_before = db_session.query(Match).count()
        posts_before = db_session.query(Post).count()

        res = client.post(
            "/api/v1/match-candidates/preview",
            headers=owner,
            json={
                "post_type": "lost",
                "category": "wallet",
                "description": shared_desc,
                "location_text": shared_loc,
                "event_time_start": "2026-06-22T08:00:00+07:00",
                "event_time_end": "2026-06-22T12:00:00+07:00",
            },
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["count"] >= 1
        assert len(body["items"]) == body["count"]

        candidate_ids = [item["candidate_post_id"] for item in body["items"]]
        assert found_id in candidate_ids

        top = body["items"][0]
        assert top["score"] >= 50.0
        assert top["score_level"] in {"weak", "medium", "high"}
        breakdown = top["score_breakdown_json"]
        for key in (
            "category_score",
            "location_score",
            "time_score",
            "keyword_score",
            "identity_score_if_available",
        ):
            assert key in breakdown

        public_post = top["candidate_post"]
        assert public_post["id"] == top["candidate_post_id"]
        assert public_post["post_type"] == "found"
        assert public_post["category"] == "wallet"
        assert "title_public" in public_post
        # Public-safe: no private fields on candidate_post payload.
        assert "description_private" not in public_post
        assert "private_identifying_info" not in public_post
        assert "raw_form_json_private" not in public_post
        # Preview items are not startable candidates (no persisted row id).
        assert "id" not in top or top.get("id") is None or "source_post_id" not in top
        assert "source_post_id" not in top

        # No side effects: no new candidates, matches, or posts from preview.
        assert db_session.query(MatchCandidate).count() == mc_before
        assert db_session.query(Match).count() == match_before
        assert db_session.query(Post).count() == posts_before

        # Scores are ranked high → low.
        scores = [item["score"] for item in body["items"]]
        assert scores == sorted(scores, reverse=True)

    def test_preview_excludes_inactive_and_wrong_category(
        self, client, auth_headers, get_or_create_second_user_headers, db_session
    ):
        owner = auth_headers
        second = get_or_create_second_user_headers()

        active_found = self._create_and_publish_post(
            client,
            second,
            post_type="found",
            category="wallet",
            description="Campus wallet brown leather near cafe",
            location="Student cafe",
        )
        self._create_and_publish_post(
            client,
            second,
            post_type="found",
            category="key",
            description="Campus wallet brown leather near cafe",
            location="Student cafe",
        )
        self._create_and_publish_post(
            client,
            second,
            post_type="found",
            category="wallet",
            description="Campus wallet brown leather near cafe",
            location="Student cafe",
            status=PostStatus.RETURNED,
            db_session=db_session,
        )

        res = client.post(
            "/api/v1/match-candidates/preview",
            headers=owner,
            json={
                "post_type": "lost",
                "category": "wallet",
                "description": "Campus wallet brown leather near cafe",
                "location_text": "Student cafe",
                "event_time_start": "2026-06-22T08:00:00+07:00",
                "event_time_end": "2026-06-22T12:00:00+07:00",
            },
        )
        assert res.status_code == 200, res.text
        ids = [item["candidate_post_id"] for item in res.json()["items"]]
        assert active_found in ids
        assert all(
            item["candidate_post"]["category"] == "wallet" for item in res.json()["items"]
        )
        assert all(
            item["candidate_post"]["status"] == "active" for item in res.json()["items"]
        )

    def test_preview_returns_empty_when_no_suitable_match(
        self, client, auth_headers, get_or_create_second_user_headers
    ):
        second = get_or_create_second_user_headers()
        # Only a key post exists; wallet preview should be empty.
        self._create_and_publish_post(
            client,
            second,
            post_type="found",
            category="key",
            description="Blue keychain near gate",
            location="Gate C",
        )

        res = client.post(
            "/api/v1/match-candidates/preview",
            headers=auth_headers,
            json={
                "post_type": "lost",
                "category": "wallet",
                "description": "Brown wallet near library",
                "location_text": "Library",
            },
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["count"] == 0
        assert body["items"] == []
        assert body["message"]

    def test_preview_rejects_private_identifying_info_field(self, client, auth_headers):
        res = client.post(
            "/api/v1/match-candidates/preview",
            headers=auth_headers,
            json={
                "post_type": "lost",
                "category": "wallet",
                "description": "wallet",
                "private_identifying_info": "should-not-be-accepted 0938123432",
            },
        )
        assert res.status_code == 422
        text = res.text.lower()
        assert "private_identifying_info" in text
        assert "0938123432" not in text

    def test_preview_requires_auth(self, client):
        res = client.post(
            "/api/v1/match-candidates/preview",
            json={
                "post_type": "lost",
                "category": "wallet",
                "description": "wallet",
            },
        )
        assert res.status_code in (401, 403)

    def test_preview_requires_post_type_and_category(self, client, auth_headers):
        res = client.post(
            "/api/v1/match-candidates/preview",
            headers=auth_headers,
            json={"description": "something lost"},
        )
        assert res.status_code == 422
