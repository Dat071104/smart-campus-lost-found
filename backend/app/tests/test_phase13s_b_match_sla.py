from __future__ import annotations

import time

from app.models.match_candidate import MatchCandidate


class TestPhase13SBMatchSLA:
    """Proves the "match within <= 3 minutes" requirement is a max-SLA that is
    trivially met, because candidate generation is synchronous request/response
    work (POST /{post_id}/match-candidates/run), not a background job. There is
    no scheduler or delay to build; this suite times the actual call.
    """

    def _create_and_publish_post(
        self,
        client,
        auth_headers,
        description,
        location,
        post_type,
        category="wallet",
        event_time_start="2026-06-22T08:00:00+07:00",
        event_time_end="2026-06-22T12:00:00+07:00",
        private_identifying_info="",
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
            "raw_form_json_private": raw_form_json_private or {},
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

    def test_forward_lost_then_found_candidate_within_sla(
        self, client, auth_headers, get_or_create_second_user_headers
    ):
        """LOST posted first, then a matching FOUND. Running candidate
        generation for the new FOUND post must produce a candidate, and the
        wall-clock time of that call (the only synchronous work involved) must
        be far under the 3-minute SLA ceiling.
        """
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        lost_id = self._create_and_publish_post(
            client,
            owner_headers,
            description="Lost wallet near library, brown leather.",
            location="Library",
            post_type="lost",
            category="wallet",
        )

        found_id = self._create_and_publish_post(
            client,
            second_headers,
            description="Found wallet near library, brown leather.",
            location="Library",
            post_type="found",
            category="wallet",
        )

        start = time.monotonic()
        run_res = client.post(f"/api/v1/posts/{found_id}/match-candidates/run", headers=second_headers)
        elapsed_ms = (time.monotonic() - start) * 1000.0
        assert run_res.status_code == 200

        print(f"\n[phase13s_b] forward run elapsed_ms={elapsed_ms:.2f}")

        # SLA: <= 3 minutes (180000ms). Matching is synchronous, so this is
        # asserted far tighter (<3000ms) to catch real regressions, while the
        # comment above documents the actual contractual ceiling.
        assert elapsed_ms < 3000.0

        cand_res = client.get(f"/api/v1/posts/{found_id}/match-candidates", headers=second_headers)
        assert cand_res.status_code == 200
        candidate_post_ids = [c["candidate_post_id"] for c in cand_res.json()]
        assert lost_id in candidate_post_ids

    def test_reverse_found_exists_then_lost_matches_it(
        self, client, auth_headers, get_or_create_second_user_headers
    ):
        """A FOUND post already exists; a new LOST post is created afterward.
        Running candidate generation for the new LOST post must find the
        pre-existing FOUND post as a candidate — proving order-independence.
        """
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        found_id = self._create_and_publish_post(
            client,
            second_headers,
            description="Found black backpack near cafeteria.",
            location="Cafeteria",
            post_type="found",
            category="electronics",
        )

        lost_id = self._create_and_publish_post(
            client,
            owner_headers,
            description="Lost black backpack near cafeteria.",
            location="Cafeteria",
            post_type="lost",
            category="electronics",
        )

        start = time.monotonic()
        run_res = client.post(f"/api/v1/posts/{lost_id}/match-candidates/run", headers=owner_headers)
        elapsed_ms = (time.monotonic() - start) * 1000.0
        assert run_res.status_code == 200

        print(f"\n[phase13s_b] reverse run elapsed_ms={elapsed_ms:.2f}")
        assert elapsed_ms < 3000.0

        cand_res = client.get(f"/api/v1/posts/{lost_id}/match-candidates", headers=owner_headers)
        assert cand_res.status_code == 200
        candidate_post_ids = [c["candidate_post_id"] for c in cand_res.json()]
        assert found_id in candidate_post_ids

    def test_unrelated_post_does_not_produce_spurious_candidate(
        self, client, auth_headers, get_or_create_second_user_headers
    ):
        """Guard against the forward/reverse tests passing on noise: an
        unrelated post (different category, different location/time, no
        keyword overlap) must not surface as a candidate.
        """
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        lost_id = self._create_and_publish_post(
            client,
            owner_headers,
            description="Lost wallet near library, brown leather.",
            location="Library",
            post_type="lost",
            category="wallet",
        )

        unrelated_found_id = self._create_and_publish_post(
            client,
            second_headers,
            description="Found umbrella near gymnasium.",
            location="Gymnasium",
            post_type="found",
            category="other",
            event_time_start="2026-07-20T08:00:00+07:00",
            event_time_end="2026-07-20T12:00:00+07:00",
        )

        run_res = client.post(f"/api/v1/posts/{lost_id}/match-candidates/run", headers=owner_headers)
        assert run_res.status_code == 200

        cand_res = client.get(f"/api/v1/posts/{lost_id}/match-candidates", headers=owner_headers)
        assert cand_res.status_code == 200
        candidate_post_ids = [c["candidate_post_id"] for c in cand_res.json()]
        assert unrelated_found_id not in candidate_post_ids

    def test_candidate_response_has_no_private_field_leak(
        self, client, auth_headers, get_or_create_second_user_headers, db_session
    ):
        """The match-candidates response (and the underlying score breakdown)
        must not leak private fields or raw PII, mirroring test_phase6's
        privacy assertions but scoped to this SLA suite's own posts.
        """
        owner_headers = auth_headers
        second_headers = get_or_create_second_user_headers()

        raw_phone = "0938123432"
        raw_email = "nguyenvana@student.edu.vn"
        private_note = "Sieu nhay cam, MSSV 2251120345"

        lost_id = self._create_and_publish_post(
            client,
            owner_headers,
            description="Lost wallet near library, brown leather.",
            location="Library",
            post_type="lost",
            category="wallet",
            private_identifying_info=private_note,
            raw_form_json_private={"phone": raw_phone, "email": raw_email},
        )

        found_id = self._create_and_publish_post(
            client,
            second_headers,
            description="Found wallet near library, brown leather.",
            location="Library",
            post_type="found",
            category="wallet",
            private_identifying_info=private_note,
            raw_form_json_private={"phone": raw_phone, "email": raw_email},
        )

        run_res = client.post(f"/api/v1/posts/{found_id}/match-candidates/run", headers=second_headers)
        assert run_res.status_code == 200

        cand_res = client.get(f"/api/v1/posts/{found_id}/match-candidates", headers=second_headers)
        assert cand_res.status_code == 200
        body_text = cand_res.text

        assert "description_private" not in body_text
        assert "raw_form_json_private" not in body_text
        assert "private_identifying_info" not in body_text
        assert raw_phone not in body_text
        assert raw_email not in body_text
        assert private_note not in body_text

        candidates = cand_res.json()
        assert any(c["candidate_post_id"] == lost_id for c in candidates)

        # Sanity check directly against the DB row too (belt-and-suspenders):
        # the breakdown JSON must only ever contain numeric scores, no PII.
        db_session.expire_all()
        mc = (
            db_session.query(MatchCandidate)
            .filter(MatchCandidate.source_post_id == found_id, MatchCandidate.candidate_post_id == lost_id)
            .first()
        )
        assert mc is not None
        assert all(isinstance(v, (int, float)) for v in mc.score_breakdown_json.values())
