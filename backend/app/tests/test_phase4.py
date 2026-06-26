from __future__ import annotations

from uuid import UUID, uuid4

from app.models.enums import PostStatus
from app.models.post import Post

RAW_NAME = "Nguy\u1ec5n V\u0103n An"
RAW_PHONE = "0938123432"
RAW_LOCATION = "Gap Nguy\u1ec5n V\u0103n An tai 0938123432"
RAW_LOWERCASE_NAME = "nguyen van an"
RAW_LOWERCASE_LOCATION = "the cua tran thi binh roi o thu vien"

VALID_DRAFT_PAYLOAD = {
    "post_type": "lost",
    "category": "wallet",
    "description": "Mat vi cua Nguy\u1ec5n V\u0103n An, lien he SDT: 0938123432",
    "private_identifying_info": "CCCD: 079203004525, email: nguyenvana@student.edu.vn",
    "location_text": RAW_LOCATION,
    "event_time_start": "2026-06-22T08:00:00+07:00",
    "event_time_end": "2026-06-22T12:00:00+07:00",
    "raw_form_json_private": {
        "finder_note": "Gap o canteen",
        "owner_name": RAW_NAME,
        "owner_phone": RAW_PHONE,
    },
}


class TestPhase4Endpoints:
    def _create_draft(self, client, auth_headers) -> str:
        response = client.post("/api/v1/posts/drafts", json=VALID_DRAFT_PAYLOAD, headers=auth_headers)
        assert response.status_code == 201
        return response.json()["id"]

    def _preview(self, client, draft_id: str, auth_headers):
        return client.post(f"/api/v1/posts/drafts/{draft_id}/preview", headers=auth_headers)

    def _publish(self, client, draft_id: str, auth_headers, preview_token: str | None, confirm: bool = True):
        return client.post(
            f"/api/v1/posts/drafts/{draft_id}/publish",
            json={"confirm": confirm, "preview_token": preview_token},
            headers=auth_headers,
        )

    def test_preview_requires_auth(self, client):
        response = client.post(f"/api/v1/posts/drafts/{uuid4()}/preview")
        assert response.status_code == 401
        data = response.json()
        assert data["error_code"] == "authentication_required"
        assert "message_key" in data

    def test_publish_requires_auth(self, client):
        response = client.post(
            f"/api/v1/posts/drafts/{uuid4()}/publish",
            json={"confirm": True, "preview_token": "preview-token"},
        )
        assert response.status_code == 401
        data = response.json()
        assert data["error_code"] == "authentication_required"
        assert "message_key" in data

    def test_preview_owner_only(self, client, auth_headers, get_or_create_second_user_headers):
        draft_id = self._create_draft(client, auth_headers)
        second_headers = get_or_create_second_user_headers()

        response = self._preview(client, draft_id, second_headers)
        assert response.status_code == 403
        data = response.json()
        assert data["error_code"] == "forbidden"
        assert "message_key" in data

    def test_publish_owner_only_even_with_foreign_token(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
    ):
        draft_id = self._create_draft(client, auth_headers)
        preview_response = self._preview(client, draft_id, auth_headers)
        assert preview_response.status_code == 200
        preview_token = preview_response.json()["preview_token"]
        second_headers = get_or_create_second_user_headers()

        response = self._publish(client, draft_id, second_headers, preview_token)
        assert response.status_code == 403
        data = response.json()
        assert data["error_code"] == "forbidden"
        assert "message_key" in data

    def test_preview_returns_public_safe_fields_and_preview_token(self, client, auth_headers):
        draft_id = self._create_draft(client, auth_headers)

        response = self._preview(client, draft_id, auth_headers)
        assert response.status_code == 200

        data = response.json()
        body = response.text
        assert data["status"] == "draft"
        assert data["preview_token"]
        assert data["location_public"] is not None
        assert RAW_NAME not in body
        assert RAW_PHONE not in body
        assert RAW_LOCATION not in body
        assert "description_private" not in data
        assert "raw_form_json_private" not in data
        assert "location_text" not in data

    def test_preview_does_not_set_active_or_save_public_fields(self, client, auth_headers):
        draft_id = self._create_draft(client, auth_headers)

        preview_response = self._preview(client, draft_id, auth_headers)
        assert preview_response.status_code == 200
        preview_data = preview_response.json()
        assert preview_data["status"] == "draft"
        assert "093 *** **32" in preview_data["description_public"]

        detail_response = client.get(f"/api/v1/posts/drafts/{draft_id}", headers=auth_headers)
        assert detail_response.status_code == 200
        detail_data = detail_response.json()
        assert detail_data["status"] == "draft"
        assert detail_data["title_public"] == ""
        assert detail_data["description_public"] is None
        assert detail_data["location_text"] == RAW_LOCATION

    def test_preview_masks_lowercase_full_names_in_public_fields(self, client, auth_headers):
        payload = {
            **VALID_DRAFT_PAYLOAD,
            "description": "toi gap nguyen van an o san bong",
            "location_text": RAW_LOWERCASE_LOCATION,
        }

        create_response = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert create_response.status_code == 201
        draft_id = create_response.json()["id"]

        preview_response = self._preview(client, draft_id, auth_headers)
        assert preview_response.status_code == 200
        preview_data = preview_response.json()
        preview_body = preview_response.text

        assert RAW_LOWERCASE_NAME not in preview_body
        assert "tran thi binh" not in preview_body
        assert "n**** v**** a" in (preview_data["description_public"] or "")
        assert "t**** t**** b****" in (preview_data["location_public"] or "")

    def test_publish_without_confirm_rejected(self, client, auth_headers):
        draft_id = self._create_draft(client, auth_headers)
        preview_token = self._preview(client, draft_id, auth_headers).json()["preview_token"]

        response = self._publish(client, draft_id, auth_headers, preview_token, confirm=False)
        assert response.status_code == 400
        data = response.json()
        assert data["error_code"] == "publish_not_confirmed"
        assert "message_key" in data

    def test_publish_requires_preview_token(self, client, auth_headers):
        draft_id = self._create_draft(client, auth_headers)

        response = self._publish(client, draft_id, auth_headers, None)
        assert response.status_code == 400
        data = response.json()
        assert data["error_code"] == "preview_required"
        assert "message_key" in data

    def test_publish_rejects_invalid_preview_token(self, client, auth_headers):
        draft_id = self._create_draft(client, auth_headers)

        response = self._publish(client, draft_id, auth_headers, "invalid-token")
        assert response.status_code == 400
        data = response.json()
        assert data["error_code"] == "invalid_preview_token"
        assert "message_key" in data

    def test_publish_with_valid_preview_token_succeeds_and_hides_private_fields(
        self,
        client,
        auth_headers,
        db_session,
    ):
        draft_id = self._create_draft(client, auth_headers)
        preview_token = self._preview(client, draft_id, auth_headers).json()["preview_token"]

        response = self._publish(client, draft_id, auth_headers, preview_token)
        assert response.status_code == 200

        data = response.json()
        body = response.text
        assert data["status"] == "active"
        assert RAW_NAME not in body
        assert RAW_PHONE not in body
        assert RAW_LOCATION not in body
        assert "description_private" not in data
        assert "raw_form_json_private" not in data
        assert "location_text" not in data
        assert "093 *** **32" in data["description_public"]
        assert data["location_public"] is not None

        post = db_session.get(Post, UUID(draft_id))
        assert post is not None
        assert post.status == PostStatus.ACTIVE
        assert RAW_NAME not in (post.title_public or "")
        assert RAW_PHONE not in (post.title_public or "")
        assert RAW_LOCATION not in (post.title_public or "")
        assert RAW_NAME not in (post.description_public or "")
        assert RAW_PHONE not in (post.description_public or "")
        assert RAW_LOCATION not in (post.description_public or "")

    def test_publish_token_fails_after_draft_content_changes(self, client, auth_headers, db_session):
        draft_id = self._create_draft(client, auth_headers)
        preview_token = self._preview(client, draft_id, auth_headers).json()["preview_token"]

        post = db_session.get(Post, UUID(draft_id))
        assert post is not None
        post.location_text = "Gap Tran Thi Binh tai 0901234567"
        db_session.add(post)
        db_session.commit()

        invalid_response = self._publish(client, draft_id, auth_headers, preview_token)
        assert invalid_response.status_code == 400
        invalid_data = invalid_response.json()
        assert invalid_data["error_code"] == "invalid_preview_token"
        assert "message_key" in invalid_data

        new_preview_response = self._preview(client, draft_id, auth_headers)
        assert new_preview_response.status_code == 200
        new_preview_token = new_preview_response.json()["preview_token"]

        publish_response = self._publish(client, draft_id, auth_headers, new_preview_token)
        assert publish_response.status_code == 200
        publish_data = publish_response.json()
        assert publish_data["status"] == "active"
        assert "090 *** **67" in publish_data["location_public"]

    def test_non_draft_cannot_preview_or_publish_again(self, client, auth_headers):
        draft_id = self._create_draft(client, auth_headers)
        preview_token = self._preview(client, draft_id, auth_headers).json()["preview_token"]
        publish_response = self._publish(client, draft_id, auth_headers, preview_token)
        assert publish_response.status_code == 200

        preview_again = self._preview(client, draft_id, auth_headers)
        assert preview_again.status_code == 400
        assert preview_again.json()["error_code"] == "invalid_post_status"

        publish_again = self._publish(client, draft_id, auth_headers, preview_token)
        assert publish_again.status_code == 400
        assert publish_again.json()["error_code"] == "invalid_post_status"

    def test_nonexistent_post_returns_standard_error(self, client, auth_headers):
        response = self._preview(client, str(uuid4()), auth_headers)
        assert response.status_code == 404
        data = response.json()
        assert data["error_code"] == "post_not_found"
        assert "message_key" in data
