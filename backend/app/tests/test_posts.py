from __future__ import annotations

from uuid import uuid4

from app.models.enums import PostCategory, PostType

VALID_DRAFT_PAYLOAD = {
    "post_type": "lost",
    "category": "wallet",
    "description": "Lost brown wallet near library",
    "private_identifying_info": "Brown leather wallet with initials ABC",
    "location_text": "Library main entrance",
    "event_time_start": "2026-06-22T08:00:00+07:00",
    "event_time_end": "2026-06-22T12:00:00+07:00",
}


class TestDraftCreation:
    def test_authenticated_user_can_create_lost_draft(self, client, auth_headers):
        payload = {**VALID_DRAFT_PAYLOAD, "post_type": "lost"}
        response = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert response.status_code == 201
        data = response.json()
        assert data["post_type"] == "lost"
        assert data["status"] == "draft"
        assert "Brown leather wallet with initials ABC" in data["description_private"]

    def test_authenticated_user_can_create_found_draft(self, client, auth_headers):
        payload = {**VALID_DRAFT_PAYLOAD, "post_type": "found", "category": "phone"}
        response = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert response.status_code == 201
        data = response.json()
        assert data["post_type"] == "found"
        assert data["status"] == "draft"

    def test_draft_status_remains_draft(self, client, auth_headers):
        response = client.post("/api/v1/posts/drafts", json=VALID_DRAFT_PAYLOAD, headers=auth_headers)
        assert response.status_code == 201
        data = response.json()
        assert data["status"] == "draft"

    def test_owner_user_id_comes_from_auth_not_request_body(self, client, auth_headers):
        another_uuid = str(uuid4())
        payload = {
            **VALID_DRAFT_PAYLOAD,
            "owner_user_id": another_uuid,
        }
        response = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert response.status_code == 201
        data = response.json()
        assert data["owner_user_id"] != another_uuid
        assert "owner_user_id" in data

    def test_raw_sensitive_input_stored_in_private_fields(self, client, auth_headers):
        payload = {
            **VALID_DRAFT_PAYLOAD,
            "description": "Lost brown wallet near library",
            "private_identifying_info": "Contact: 0938123432 - Nguyen Van A",
            "raw_form_json_private": {"student_id": "2251120345", "phone": "0938123432"},
        }
        response = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert response.status_code == 201
        data = response.json()
        assert "0938123432" in data["description_private"]
        assert "Nguyen Van A" in data["description_private"]
        assert data["raw_form_json_private"] == {"student_id": "2251120345", "phone": "0938123432"}
        assert data["title_public"] == ""
        assert data["description_public"] is None

    def test_public_fields_do_not_contain_raw_pii(self, client, auth_headers):
        payload = {
            **VALID_DRAFT_PAYLOAD,
            "description": "Found a wallet near building A",
            "private_identifying_info": "Contact: 0938123432 - Nguyen Van A",
        }
        response = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert response.status_code == 201
        data = response.json()
        assert "0938123432" not in (data.get("title_public") or "")
        assert "0938123432" not in (data.get("description_public") or "")
        assert data["title_public"] == ""
        assert data["description_public"] is None

    def test_unauthenticated_create_draft_is_rejected(self, client):
        response = client.post("/api/v1/posts/drafts", json=VALID_DRAFT_PAYLOAD)
        assert response.status_code == 401
        body = response.json()
        assert body["error_code"] == "authentication_required"
        assert "message_key" in body

    def test_invalid_category_is_rejected(self, client, auth_headers):
        payload = {**VALID_DRAFT_PAYLOAD, "category": "invalid_category"}
        response = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert response.status_code == 422
        body = response.json()
        assert body["error_code"] == "request_validation_error"

    def test_invalid_post_type_is_rejected(self, client, auth_headers):
        payload = {**VALID_DRAFT_PAYLOAD, "post_type": "sold"}
        response = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert response.status_code == 422
        body = response.json()
        assert body["error_code"] == "request_validation_error"

    def test_event_time_end_before_start_is_rejected(self, client, auth_headers):
        payload = {
            **VALID_DRAFT_PAYLOAD,
            "event_time_start": "2026-06-22T12:00:00+07:00",
            "event_time_end": "2026-06-22T08:00:00+07:00",
        }
        response = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert response.status_code == 422
        body = response.json()
        assert body["error_code"] == "invalid_time_range"

    def test_no_password_or_hash_leaks_in_draft_response(self, client, auth_headers):
        response = client.post("/api/v1/posts/drafts", json=VALID_DRAFT_PAYLOAD, headers=auth_headers)
        assert response.status_code == 201
        data = response.json()
        sensitive_keys = {"password", "hashed_password", "password_hash", "hash"}
        for key in sensitive_keys:
            assert key not in data


class TestDraftAccess:
    def test_non_owner_cannot_read_another_users_draft(self, client, auth_headers, get_or_create_second_user_headers):
        # Create a draft with the first user
        create_response = client.post("/api/v1/posts/drafts", json=VALID_DRAFT_PAYLOAD, headers=auth_headers)
        assert create_response.status_code == 201
        draft_id = create_response.json()["id"]

        # Try to read with second user
        second_headers = get_or_create_second_user_headers()
        read_response = client.get(f"/api/v1/posts/drafts/{draft_id}", headers=second_headers)
        assert read_response.status_code == 403
        body = read_response.json()
        assert body["error_code"] == "forbidden"

    def test_owner_can_read_own_draft_with_private_fields(self, client, auth_headers):
        payload = {
            **VALID_DRAFT_PAYLOAD,
            "private_identifying_info": "Private note: gold bracelet",
        }
        create_response = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert create_response.status_code == 201
        draft_id = create_response.json()["id"]

        read_response = client.get(f"/api/v1/posts/drafts/{draft_id}", headers=auth_headers)
        assert read_response.status_code == 200
        data = read_response.json()
        assert "gold bracelet" in data["description_private"]
        assert data["owner_user_id"] is not None

    def test_unauthenticated_cannot_read_draft(self, client, auth_headers):
        create_response = client.post("/api/v1/posts/drafts", json=VALID_DRAFT_PAYLOAD, headers=auth_headers)
        assert create_response.status_code == 201
        draft_id = create_response.json()["id"]

        read_response = client.get(f"/api/v1/posts/drafts/{draft_id}")
        assert read_response.status_code == 401

    def test_nonexistent_draft_returns_404(self, client, auth_headers):
        fake_id = str(uuid4())
        response = client.get(f"/api/v1/posts/drafts/{fake_id}", headers=auth_headers)
        assert response.status_code == 404
        body = response.json()
        assert body["error_code"] == "post_not_found"