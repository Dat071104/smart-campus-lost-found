from __future__ import annotations

import io
import math
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from app.core.config import get_settings
from app.models.conversation import Conversation
from app.models.enums import PostCategory, PostStatus
from app.models.match import Match
from app.models.match_candidate import MatchCandidate
from app.models.message import Message
from app.models.notification import Notification
from app.models.post import Post
from app.services.embeddings import (
    EMBEDDING_DIMENSION,
    get_embedding_provider,
    get_post_embedding_text,
)
from app.services.matching import calculate_match_score, calculate_semantic_score

RAW_NAME = "Nguyễn Văn An"
RAW_PHONE = "0938123432"
RAW_EMAIL = "nguyenvana@student.edu.vn"
RAW_STUDENT_ID = "2251120345"
RAW_CCCD = "079203004525"
RAW_LICENSE = "59A1-12345"
RAW_LOCATION = f"Gap {RAW_NAME} tai {RAW_PHONE}"


def _make_jpeg_bytes(size: int = 512) -> bytes:
    header = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    padding = b"\x00" * max(0, size - len(header) - 2)
    return header + padding + b"\xff\xd9"


def _publishable_payload(
    *,
    post_type: str = "lost",
    category: str = "wallet",
    description: str = "Lost black wallet near library hall A.",
    location_text: str = "Library hall A",
    event_time_start: str = "2026-06-22T08:00:00+07:00",
    event_time_end: str = "2026-06-22T12:00:00+07:00",
    private_identifying_info: str = "Contact secret owner only",
    raw_form_json_private: dict | None = None,
) -> dict:
    return {
        "post_type": post_type,
        "category": category,
        "description": description,
        "location_text": location_text,
        "event_time_start": event_time_start,
        "event_time_end": event_time_end,
        "private_identifying_info": private_identifying_info,
        "raw_form_json_private": raw_form_json_private or {"secret": "data"},
    }


def _create_and_publish_post(
    client,
    headers: dict,
    *,
    publish: bool = True,
    **payload_overrides,
) -> str:
    payload = _publishable_payload(**payload_overrides)
    response = client.post("/api/v1/posts/drafts", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    post_id = response.json()["id"]

    if not publish:
        return post_id

    preview_response = client.post(f"/api/v1/posts/drafts/{post_id}/preview", headers=headers)
    assert preview_response.status_code == 200, preview_response.text
    preview_token = preview_response.json()["preview_token"]

    publish_response = client.post(
        f"/api/v1/posts/drafts/{post_id}/publish",
        json={"confirm": True, "preview_token": preview_token},
        headers=headers,
    )
    assert publish_response.status_code == 200, publish_response.text
    return post_id


def _get_candidate_ids(client, source_post_id: str, headers: dict) -> list[str]:
    response = client.get(f"/api/v1/posts/{source_post_id}/match-candidates", headers=headers)
    assert response.status_code == 200, response.text
    return [candidate["candidate_post_id"] for candidate in response.json()]


def _enable_semantic_matching(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "enable_semantic_matching", True)


def _vector_dot(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right))


def test_phase10_schema_uses_vector_extension_and_vector_384(db_session) -> None:
    extension_name = db_session.execute(
        text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
    ).scalar_one()
    column_type = db_session.execute(
        text(
            """
            SELECT format_type(a.atttypid, a.atttypmod)
            FROM pg_attribute a
            JOIN pg_class c ON a.attrelid = c.oid
            JOIN pg_namespace n ON c.relnamespace = n.oid
            WHERE n.nspname = 'public'
              AND c.relname = 'posts'
              AND a.attname = 'embedding'
              AND NOT a.attisdropped
            """
        )
    ).scalar_one()

    assert extension_name == "vector"
    assert column_type == "vector(384)"


def test_get_post_embedding_text_uses_public_safe_fields_only() -> None:
    post = Post(
        id=uuid4(),
        owner_user_id=uuid4(),
        post_type="lost",
        category=PostCategory.WALLET,
        title_public="[Lost] Wallet - Library hall A",
        description_public="Black wallet near hall A. Phone masked: 093 *** **32.",
        description_private=(
            f"{RAW_NAME} {RAW_PHONE} {RAW_EMAIL} {RAW_STUDENT_ID} {RAW_CCCD} {RAW_LICENSE}"
        ),
        raw_form_json_private={
            "owner_name": RAW_NAME,
            "owner_phone": RAW_PHONE,
            "owner_email": RAW_EMAIL,
        },
        location_text=RAW_LOCATION,
        status=PostStatus.ACTIVE,
    )

    embedding_text = get_post_embedding_text(post)

    assert "title: [Lost] Wallet - Library hall A" in embedding_text
    assert "description: Black wallet near hall A. Phone masked: 093 *** **32." in embedding_text
    assert "category: wallet" in embedding_text
    assert "location:" in embedding_text
    assert "description_private" not in embedding_text
    assert "raw_form_json_private" not in embedding_text
    assert RAW_PHONE not in embedding_text
    assert RAW_EMAIL not in embedding_text
    assert RAW_STUDENT_ID not in embedding_text
    assert RAW_CCCD not in embedding_text
    assert RAW_LICENSE not in embedding_text
    assert RAW_NAME not in embedding_text
    assert RAW_LOCATION not in embedding_text


def test_get_post_embedding_text_does_not_leak_phase4_pii_samples() -> None:
    post = Post(
        id=uuid4(),
        owner_user_id=uuid4(),
        post_type="lost",
        category=PostCategory.STUDENT_CARD,
        title_public=f"[Lost] Student card - {RAW_LOCATION}",
        description_public=(
            f"Mat the cua {RAW_NAME}, lien he {RAW_PHONE}, email {RAW_EMAIL}, MSSV {RAW_STUDENT_ID}, CCCD {RAW_CCCD}"
        ),
        description_private="private",
        raw_form_json_private={"secret": RAW_NAME},
        location_text=RAW_LOCATION,
        status=PostStatus.ACTIVE,
    )

    embedding_text = get_post_embedding_text(post)

    for pii in [RAW_NAME, RAW_PHONE, RAW_EMAIL, RAW_STUDENT_ID, RAW_CCCD]:
        assert pii not in embedding_text

    assert "student card" in embedding_text.lower()
    assert "***" in embedding_text


def test_embedding_provider_returns_deterministic_384d_unit_vectors() -> None:
    provider = get_embedding_provider()
    embedding_one = provider.generate_embedding("title: student card\ncategory: student card\nlocation: parking")
    embedding_two = provider.generate_embedding("title: student card\ncategory: student card\nlocation: parking")

    assert len(embedding_one) == EMBEDDING_DIMENSION
    assert embedding_one == embedding_two
    assert any(value != 0.0 for value in embedding_one)
    assert math.isclose(math.sqrt(sum(value * value for value in embedding_one)), 1.0, abs_tol=1e-6)


def test_semantic_similarity_prefers_near_meaning_text() -> None:
    provider = get_embedding_provider()
    source_vector = provider.generate_embedding("title: student card\ncategory: student card\nlocation: parking")
    near_vector = provider.generate_embedding("title: campus card\ncategory: student card\nlocation: parking")
    far_vector = provider.generate_embedding("title: water bottle\ncategory: other\nlocation: swimming pool")

    near_similarity = _vector_dot(source_vector, near_vector)
    far_similarity = _vector_dot(source_vector, far_vector)

    assert near_similarity > far_similarity
    assert near_similarity > 0.5


def test_semantic_score_is_added_to_breakdown_when_embeddings_available(
    client,
    auth_headers,
    get_or_create_second_user_headers,
    db_session,
    monkeypatch,
) -> None:
    _enable_semantic_matching(monkeypatch)
    second_headers = get_or_create_second_user_headers()

    source_id = _create_and_publish_post(
        client,
        auth_headers,
        post_type="lost",
        category="wallet",
        description="Lost black wallet near library hall A.",
        location_text="Library hall A",
    )
    candidate_id = _create_and_publish_post(
        client,
        second_headers,
        post_type="found",
        category="wallet",
        description="Found black wallet near library hall A.",
        location_text="Library hall A",
    )

    run_response = client.post(f"/api/v1/posts/{source_id}/match-candidates/run", headers=auth_headers)
    assert run_response.status_code == 200, run_response.text

    candidate_response = client.get(f"/api/v1/posts/{source_id}/match-candidates", headers=auth_headers)
    assert candidate_response.status_code == 200, candidate_response.text
    candidate_record = next(
        candidate for candidate in candidate_response.json()
        if candidate["candidate_post_id"] == candidate_id
    )

    assert "semantic_score" in candidate_record["score_breakdown_json"]
    assert candidate_record["score_breakdown_json"]["semantic_score"] >= 0.0

    source_post = db_session.get(Post, UUID(source_id))
    candidate_post = db_session.get(Post, UUID(candidate_id))
    assert source_post is not None and candidate_post is not None
    assert source_post.embedding is not None
    assert candidate_post.embedding is not None
    assert len(source_post.embedding) == EMBEDDING_DIMENSION
    assert len(candidate_post.embedding) == EMBEDDING_DIMENSION
    assert calculate_semantic_score(source_post, candidate_post) is not None


def test_embedding_failure_falls_back_to_phase6_rule_based_scoring(
    client,
    auth_headers,
    get_or_create_second_user_headers,
    db_session,
    monkeypatch,
) -> None:
    second_headers = get_or_create_second_user_headers()

    source_id = _create_and_publish_post(
        client,
        auth_headers,
        post_type="lost",
        category="wallet",
        description="Lost wallet near hall B.",
        location_text="Hall B",
    )
    candidate_id = _create_and_publish_post(
        client,
        second_headers,
        post_type="found",
        category="wallet",
        description="Found wallet near hall B.",
        location_text="Hall B",
    )

    source_post = db_session.get(Post, UUID(source_id))
    candidate_post = db_session.get(Post, UUID(candidate_id))
    assert source_post is not None and candidate_post is not None
    source_post.embedding = None
    candidate_post.embedding = None
    db_session.add(source_post)
    db_session.add(candidate_post)
    db_session.commit()

    import app.services.matching as matching_module

    def _boom():
        raise RuntimeError("embedding provider unavailable")

    _enable_semantic_matching(monkeypatch)
    monkeypatch.setattr(matching_module, "get_embedding_provider", _boom)

    run_response = client.post(f"/api/v1/posts/{source_id}/match-candidates/run", headers=auth_headers)
    assert run_response.status_code == 200, run_response.text

    db_session.expire_all()
    source_post = db_session.get(Post, UUID(source_id))
    candidate_post = db_session.get(Post, UUID(candidate_id))
    assert source_post is not None and candidate_post is not None

    record = db_session.query(MatchCandidate).filter(
        MatchCandidate.source_post_id == UUID(source_id),
        MatchCandidate.candidate_post_id == UUID(candidate_id),
    ).one()

    expected_score = calculate_match_score(source_post, candidate_post, None)
    assert record.score == expected_score
    assert "semantic_score" not in record.score_breakdown_json


def test_semantic_matching_does_not_auto_create_match_conversation_chat_or_notification(
    client,
    auth_headers,
    get_or_create_second_user_headers,
    db_session,
    monkeypatch,
) -> None:
    _enable_semantic_matching(monkeypatch)
    second_headers = get_or_create_second_user_headers()

    source_id = _create_and_publish_post(client, auth_headers, post_type="lost", category="wallet")
    _create_and_publish_post(client, second_headers, post_type="found", category="wallet")

    run_response = client.post(f"/api/v1/posts/{source_id}/match-candidates/run", headers=auth_headers)
    assert run_response.status_code == 200, run_response.text

    assert db_session.query(MatchCandidate).count() >= 1
    assert db_session.query(Match).count() == 0
    assert db_session.query(Conversation).count() == 0
    assert db_session.query(Message).count() == 0
    assert db_session.query(Notification).count() == 0


@pytest.mark.parametrize(
    ("case_id", "candidate_overrides", "use_same_owner", "publish_candidate", "mutated_status"),
    [
        ("same_owner", {"post_type": "found", "category": "wallet"}, True, True, None),
        ("same_type", {"post_type": "lost", "category": "wallet"}, False, True, None),
        ("category_mismatch", {"post_type": "found", "category": "key"}, False, True, None),
        ("draft_candidate", {"post_type": "found", "category": "wallet"}, False, False, PostStatus.DRAFT),
        ("returned_candidate", {"post_type": "found", "category": "wallet"}, False, True, PostStatus.RETURNED),
        ("hidden_candidate", {"post_type": "found", "category": "wallet"}, False, True, PostStatus.HIDDEN),
        ("expired_candidate", {"post_type": "found", "category": "wallet"}, False, True, PostStatus.EXPIRED),
        (
            "time_window",
            {
                "post_type": "found",
                "category": "wallet",
                "event_time_start": "2026-07-10T08:00:00+07:00",
                "event_time_end": "2026-07-10T12:00:00+07:00",
            },
            False,
            True,
            None,
        ),
    ],
    ids=lambda case: case,
)
def test_hard_filters_run_before_semantic_scoring(
    client,
    auth_headers,
    get_or_create_second_user_headers,
    db_session,
    monkeypatch,
    case_id: str,
    candidate_overrides: dict,
    use_same_owner: bool,
    publish_candidate: bool,
    mutated_status: PostStatus | None,
) -> None:
    _enable_semantic_matching(monkeypatch)

    source_id = _create_and_publish_post(
        client,
        auth_headers,
        post_type="lost",
        category="wallet",
        description="Lost wallet near library hall A.",
        location_text="Library hall A",
    )
    candidate_headers = auth_headers if use_same_owner else get_or_create_second_user_headers()
    candidate_id = _create_and_publish_post(
        client,
        candidate_headers,
        publish=publish_candidate,
        description="Found wallet near library hall A.",
        location_text="Library hall A",
        **candidate_overrides,
    )

    if mutated_status is not None and publish_candidate:
        candidate_post = db_session.get(Post, UUID(candidate_id))
        assert candidate_post is not None
        candidate_post.status = mutated_status
        db_session.add(candidate_post)
        db_session.commit()

    import app.services.matching as matching_module

    def _semantic_should_not_run(*_args, **_kwargs):
        raise AssertionError(f"semantic scoring should not run for filtered case {case_id}")

    monkeypatch.setattr(matching_module, "ensure_post_embedding", _semantic_should_not_run)

    run_response = client.post(f"/api/v1/posts/{source_id}/match-candidates/run", headers=auth_headers)
    assert run_response.status_code == 200, run_response.text
    assert candidate_id not in _get_candidate_ids(client, source_id, auth_headers)


def test_phase9_image_upload_regression_still_works_with_phase10_embedding_generation(
    client,
    auth_headers,
    monkeypatch,
) -> None:
    _enable_semantic_matching(monkeypatch)

    post_id = _create_and_publish_post(
        client,
        auth_headers,
        post_type="lost",
        category="wallet",
        description="Lost wallet with image evidence.",
        location_text="Hall C",
    )

    upload_response = client.post(
        f"/api/v1/posts/{post_id}/images",
        headers=auth_headers,
        files={"file": ("evidence.jpg", io.BytesIO(_make_jpeg_bytes()), "image/jpeg")},
        params={"scope": "private"},
    )
    assert upload_response.status_code == 201, upload_response.text
    assert "embedding" not in upload_response.text


def test_phase10_source_files_are_non_empty() -> None:
    backend_root = Path(__file__).resolve().parents[2]
    migration_file = backend_root / "alembic" / "versions" / "f1e2d3c4b5a6_phase_10_semantic_matching.py"
    embeddings_file = backend_root / "app" / "services" / "embeddings.py"

    assert migration_file.read_text(encoding="utf-8").strip()
    assert embeddings_file.read_text(encoding="utf-8").strip()
