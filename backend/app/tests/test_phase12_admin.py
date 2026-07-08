from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.audit_log import AuditLog
from app.models.enums import Locale, PostStatus, ReportStatus, UserRole
from app.models.post import Post
from app.models.report import Report
from app.models.user import User
from app.services.usage_store import DBUsageStore


RAW_NAME = "Nguyễn Văn An"
RAW_PHONE = "0938123432"
RAW_EMAIL = "nguyenvana@student.edu.vn"
RAW_LICENSE = "59A1-12345"
RAW_STUDENT_ID = "2251120345"


class TestPhase12AdminModeration:
    def _create_admin_headers(self, client, db_session: Session) -> dict[str, str]:
        admin_user = User(
            email="admin@example.edu",
            password_hash=hash_password("Password123!"),
            role=UserRole.ADMIN,
            locale=Locale.EN,
        )
        db_session.add(admin_user)
        db_session.commit()

        login_response = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@example.edu", "password": "Password123!"},
        )
        assert login_response.status_code == 200
        return {"Authorization": f"Bearer {login_response.json()['access_token']}"}

    def _create_and_publish_post(
        self,
        client,
        auth_headers: dict[str, str],
        *,
        post_type: str = "lost",
        category: str = "wallet",
        description: str | None = None,
        location_text: str | None = None,
    ) -> str:
        payload = {
            "post_type": post_type,
            "category": category,
            "description": description or f"Mat vi cua {RAW_NAME}, SDT: {RAW_PHONE}, email: {RAW_EMAIL}",
            "location_text": location_text or f"Nha xe B, gap {RAW_NAME} hoac xe {RAW_LICENSE}",
            "event_time_start": "2026-06-22T08:00:00+07:00",
            "event_time_end": "2026-06-22T12:00:00+07:00",
            "private_identifying_info": f"MSSV: {RAW_STUDENT_ID}",
            "raw_form_json_private": {"email": RAW_EMAIL, "student_id": RAW_STUDENT_ID},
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

    def _report_post(
        self,
        client,
        reporter_headers: dict[str, str],
        *,
        post_id: str,
        reason_key: str = "privacy",
    ) -> str:
        report_res = client.post(
            f"/api/v1/posts/{post_id}/reports",
            json={"reason_key": reason_key},
            headers=reporter_headers,
        )
        assert report_res.status_code == 201
        return report_res.json()["id"]

    def test_non_admin_cannot_list_or_action_reports(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
    ) -> None:
        second_headers = get_or_create_second_user_headers()
        post_id = self._create_and_publish_post(client, auth_headers)
        report_id = self._report_post(client, second_headers, post_id=post_id)

        list_res = client.get("/api/v1/admin/reports", headers=auth_headers)
        assert list_res.status_code == 403

        hide_res = client.post(f"/api/v1/admin/reports/{report_id}/hide", headers=auth_headers)
        assert hide_res.status_code == 403

        dismiss_res = client.post(f"/api/v1/admin/reports/{report_id}/dismiss", headers=auth_headers)
        assert dismiss_res.status_code == 403

    def test_admin_can_list_open_reports_without_private_field_leak(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
    ) -> None:
        admin_headers = self._create_admin_headers(client, db_session)
        second_headers = get_or_create_second_user_headers()
        post_id = self._create_and_publish_post(client, auth_headers)
        self._report_post(client, second_headers, post_id=post_id)

        list_res = client.get("/api/v1/admin/reports", headers=admin_headers)
        assert list_res.status_code == 200
        body = list_res.text
        data = list_res.json()

        assert len(data) == 1
        report_item = data[0]
        assert report_item["status"] == "open"
        assert report_item["post"]["id"] == post_id
        assert report_item["can_hide"] is True
        assert report_item["can_restore"] is False
        assert report_item["can_dismiss"] is True

        assert "description_private" not in body
        assert "raw_form_json_private" not in body
        assert "location_text" not in body
        assert RAW_NAME not in body
        assert RAW_PHONE not in body
        assert RAW_EMAIL not in body
        assert RAW_LICENSE not in body
        assert RAW_STUDENT_ID not in body

    def test_admin_can_hide_reported_post_and_hidden_post_drops_from_feed_and_candidates(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        get_or_create_third_user_headers,
        db_session,
    ) -> None:
        admin_headers = self._create_admin_headers(client, db_session)
        second_headers = get_or_create_second_user_headers()
        third_headers = get_or_create_third_user_headers()

        source_post_id = self._create_and_publish_post(client, auth_headers, post_type="lost")
        candidate_post_id = self._create_and_publish_post(client, second_headers, post_type="found")
        report_id = self._report_post(client, third_headers, post_id=candidate_post_id)

        run_res = client.post(
            f"/api/v1/posts/{source_post_id}/match-candidates/run",
            headers=auth_headers,
        )
        assert run_res.status_code == 200

        candidates_before = client.get(
            f"/api/v1/posts/{source_post_id}/match-candidates",
            headers=auth_headers,
        )
        assert candidates_before.status_code == 200
        assert candidate_post_id in [item["candidate_post_id"] for item in candidates_before.json()]

        hide_res = client.post(f"/api/v1/admin/reports/{report_id}/hide", headers=admin_headers)
        assert hide_res.status_code == 200
        assert hide_res.json()["action"] == "hide"
        assert hide_res.json()["report"]["status"] == "actioned"
        assert hide_res.json()["report"]["post"]["status"] == "hidden"
        assert hide_res.json()["report"]["can_restore"] is True

        db_session.expire_all()
        hidden_post = db_session.get(Post, UUID(candidate_post_id))
        hidden_report = db_session.get(Report, UUID(report_id))
        assert hidden_post is not None
        assert hidden_post.status == PostStatus.HIDDEN
        assert hidden_report is not None
        assert hidden_report.status == ReportStatus.ACTIONED

        feed_res = client.get("/api/v1/posts")
        assert feed_res.status_code == 200
        assert candidate_post_id not in [item["id"] for item in feed_res.json()["items"]]

        candidates_after = client.get(
            f"/api/v1/posts/{source_post_id}/match-candidates",
            headers=auth_headers,
        )
        assert candidates_after.status_code == 200
        assert candidate_post_id not in [item["candidate_post_id"] for item in candidates_after.json()]

        audit_log = (
            db_session.query(AuditLog)
            .filter(
                AuditLog.entity_id == UUID(report_id),
                AuditLog.action == "admin_hide_post",
            )
            .first()
        )
        assert audit_log is not None

    def test_admin_can_restore_hidden_post_and_create_audit_log(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
    ) -> None:
        admin_headers = self._create_admin_headers(client, db_session)
        second_headers = get_or_create_second_user_headers()

        post_id = self._create_and_publish_post(client, auth_headers)
        report_id = self._report_post(client, second_headers, post_id=post_id)

        hide_res = client.post(f"/api/v1/admin/reports/{report_id}/hide", headers=admin_headers)
        assert hide_res.status_code == 200

        restore_res = client.post(f"/api/v1/admin/reports/{report_id}/restore", headers=admin_headers)
        assert restore_res.status_code == 200
        assert restore_res.json()["action"] == "restore"
        assert restore_res.json()["report"]["status"] == "reviewed"
        assert restore_res.json()["report"]["post"]["status"] == "active"

        db_session.expire_all()
        restored_post = db_session.get(Post, UUID(post_id))
        restored_report = db_session.get(Report, UUID(report_id))
        assert restored_post is not None
        assert restored_post.status == PostStatus.ACTIVE
        assert restored_report is not None
        assert restored_report.status == ReportStatus.REVIEWED

        feed_res = client.get("/api/v1/posts")
        assert feed_res.status_code == 200
        assert post_id in [item["id"] for item in feed_res.json()["items"]]

        audit_log = (
            db_session.query(AuditLog)
            .filter(
                AuditLog.entity_id == UUID(report_id),
                AuditLog.action == "admin_restore_post",
            )
            .first()
        )
        assert audit_log is not None

    def test_admin_can_dismiss_report_without_changing_post_status_and_invalid_transitions_fail(
        self,
        client,
        auth_headers,
        get_or_create_second_user_headers,
        db_session,
    ) -> None:
        admin_headers = self._create_admin_headers(client, db_session)
        second_headers = get_or_create_second_user_headers()

        dismiss_post_id = self._create_and_publish_post(client, auth_headers, description="Wallet found in library.")
        dismiss_report_id = self._report_post(client, second_headers, post_id=dismiss_post_id, reason_key="spam")

        dismiss_res = client.post(
            f"/api/v1/admin/reports/{dismiss_report_id}/dismiss",
            headers=admin_headers,
        )
        assert dismiss_res.status_code == 200
        assert dismiss_res.json()["action"] == "dismiss"
        assert dismiss_res.json()["report"]["status"] == "dismissed"
        assert dismiss_res.json()["report"]["post"]["status"] == "active"

        db_session.expire_all()
        dismissed_post = db_session.get(Post, UUID(dismiss_post_id))
        dismissed_report = db_session.get(Report, UUID(dismiss_report_id))
        assert dismissed_post is not None
        assert dismissed_post.status == PostStatus.ACTIVE
        assert dismissed_report is not None
        assert dismissed_report.status == ReportStatus.DISMISSED

        dismiss_audit = (
            db_session.query(AuditLog)
            .filter(
                AuditLog.entity_id == UUID(dismiss_report_id),
                AuditLog.action == "admin_dismiss_report",
            )
            .first()
        )
        assert dismiss_audit is not None

        invalid_hide = client.post(
            f"/api/v1/admin/reports/{dismiss_report_id}/hide",
            headers=admin_headers,
        )
        assert invalid_hide.status_code == 400
        assert invalid_hide.json()["error_code"] == "invalid_report_status"

        restore_post_id = self._create_and_publish_post(client, auth_headers, description="Phone found near canteen.")
        restore_report_id = self._report_post(client, second_headers, post_id=restore_post_id, reason_key="privacy")
        client.post(f"/api/v1/admin/reports/{restore_report_id}/hide", headers=admin_headers)

        invalid_dismiss = client.post(
            f"/api/v1/admin/reports/{restore_report_id}/dismiss",
            headers=admin_headers,
        )
        assert invalid_dismiss.status_code == 400
        assert invalid_dismiss.json()["error_code"] == "invalid_report_status"

        valid_restore = client.post(
            f"/api/v1/admin/reports/{restore_report_id}/restore",
            headers=admin_headers,
        )
        assert valid_restore.status_code == 200

        invalid_restore = client.post(
            f"/api/v1/admin/reports/{restore_report_id}/restore",
            headers=admin_headers,
        )
        assert invalid_restore.status_code == 400
        assert invalid_restore.json()["error_code"] == "invalid_report_status"

    def test_non_admin_cannot_read_governance_status(
        self,
        client,
        auth_headers,
    ) -> None:
        response = client.get("/api/v1/admin/governance-status", headers=auth_headers)
        assert response.status_code == 403

    def test_admin_can_read_governance_status_for_db_backend(
        self,
        client,
        db_session,
    ) -> None:
        admin_headers = self._create_admin_headers(client, db_session)
        DBUsageStore().check_and_increment_global_budget(db=db_session)

        response = client.get("/api/v1/admin/governance-status", headers=admin_headers)

        assert response.status_code == 200
        body = response.json()
        assert body["store_backend"] == "db"
        assert body["redis"] == "not_configured"
        assert body["budget_today_count"] == 1
        assert body["budget_today_cost"] > 0

    def test_admin_governance_status_reads_redis_snapshot_when_selected(
        self,
        client,
        db_session,
        monkeypatch,
    ) -> None:
        admin_headers = self._create_admin_headers(client, db_session)
        monkeypatch.setattr(get_settings(), "ai_store_backend", "redis")
        monkeypatch.setattr(get_settings(), "ai_quota_enabled", True)
        monkeypatch.setattr("app.api.routes.admin._probe_redis_for_admin", lambda: "ok")
        monkeypatch.setattr(
            "app.services.redis_usage_store.get_global_budget_snapshot",
            lambda: (7, 0.0007),
        )

        response = client.get("/api/v1/admin/governance-status", headers=admin_headers)

        assert response.status_code == 200
        body = response.json()
        assert body["store_backend"] == "redis"
        assert body["quota_enabled"] is True
        assert body["redis"] == "ok"
        assert body["budget_today_count"] == 7
        assert body["budget_today_cost"] == 0.0007
