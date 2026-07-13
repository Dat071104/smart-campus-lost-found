"""Deterministic local demo reset/seed for Phase 12D.

This script is intentionally destructive only when called with ``--reset``.
It truncates app data tables, then creates a fixed synthetic demo state for
manual demos and Playwright smoke checks. All data is fake and marked as demo.
"""
from __future__ import annotations

import argparse
import hashlib
import io
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID, uuid5

from PIL import Image, ImageDraw
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app as _app  # noqa: F401  (forces full model registry to load)
from app.models.access_code import AccessCode, AccessCodeRedemption
from app.models.audit_log import AuditLog
from app.models.conversation import Conversation
from app.models.enums import (
    ImageScope,
    Locale,
    PostCategory,
    PostStatus,
    PostType,
    ReportReason,
    ReportStatus,
    UserRole,
)
from app.models.image import PostImage
from app.models.match import Match
from app.models.match_candidate import MatchCandidate
from app.models.message import Message
from app.models.notification import Notification
from app.models.post import Post
from app.models.report import Report
from app.models.user import User
from app.services.images import save_image_bytes
from app.services.sanitizer import build_public_preview

DEMO_PASSWORD = "DemoPassword123!"
DEMO_NAMESPACE = UUID("1d8909f5-12d0-4c0d-9c69-1b7f4d1e2a12")
DEMO_EMAILS = {
    "lost_user": "demo-lost-user@example.com",
    "found_user": "demo-found-user@example.com",
    "third_user": "demo-third-user@example.com",
    "admin": "demo-admin@example.com",
}

# Synthetic local-only AI entitlement for seeded demo accounts.
# Hash is stored in DB; plaintext is never returned by any product API or UI.
# Bounded daily quota keeps governance meaningful in AI-enabled local compose.
_DEMO_AI_ENTITLEMENT_PLAINTEXT = "DEMO-LOCAL-AI-ENTITLEMENT-NOT-FOR-UI"
DEMO_AI_ENTITLEMENT_CODE_HASH = hashlib.sha256(
    _DEMO_AI_ENTITLEMENT_PLAINTEXT.encode("utf-8")
).hexdigest()
DEMO_AI_ENTITLEMENT_DAILY_QUOTA = 40

TRUNCATE_SQL = """
TRUNCATE TABLE
  audit_logs,
  reports,
  match_confirmations,
  matches,
  conversations,
  messages,
  notifications,
  match_candidates,
  posts,
  background_jobs,
  post_images,
  access_code_redemptions,
  access_codes,
  users
RESTART IDENTITY CASCADE
"""


@dataclass(frozen=True)
class DemoPostSeed:
    key: str
    owner_key: str
    post_type: PostType
    category: PostCategory
    location_text: str
    description_private: str
    event_time_start: datetime


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)


def _demo_uuid(name: str) -> UUID:
    return uuid5(DEMO_NAMESPACE, f"campus-lost-found-phase12d:{name}")


POST_SEEDS = [
    DemoPostSeed(
        key="lost_student_card",
        owner_key="lost_user",
        post_type=PostType.LOST,
        category=PostCategory.STUDENT_CARD,
        location_text="FAKE DEMO - Library service desk",
        description_private=(
            "FAKE DEMO LOST student-card-like item. Public text must stay generic. "
            "[PRIVATE INFO] Fake owner marker DEMO-STUDENT-0001, fake phone 0900000001."
        ),
        event_time_start=_dt("2026-07-01T09:00:00"),
    ),
    DemoPostSeed(
        key="found_student_card",
        owner_key="found_user",
        post_type=PostType.FOUND,
        category=PostCategory.STUDENT_CARD,
        location_text="FAKE DEMO - Library service desk",
        description_private=(
            "FAKE DEMO FOUND student-card-like item near the desk. "
            "[PRIVATE INFO] Fake printed marker DEMO-STUDENT-0001."
        ),
        event_time_start=_dt("2026-07-01T09:20:00"),
    ),
    DemoPostSeed(
        key="lost_wallet",
        owner_key="third_user",
        post_type=PostType.LOST,
        category=PostCategory.WALLET,
        location_text="FAKE DEMO - Cafeteria cashier",
        description_private=(
            "FAKE DEMO LOST brown wallet with campus sticker. "
            "[PRIVATE INFO] Fake card ending DEMO-4242 only."
        ),
        event_time_start=_dt("2026-07-01T12:15:00"),
    ),
    DemoPostSeed(
        key="found_phone",
        owner_key="found_user",
        post_type=PostType.FOUND,
        category=PostCategory.PHONE,
        location_text="FAKE DEMO - Building B lobby",
        description_private=(
            "FAKE DEMO FOUND black phone or electronics item. "
            "[PRIVATE INFO] Fake lock-screen label DEMO PHONE."
        ),
        event_time_start=_dt("2026-07-01T15:30:00"),
    ),
    DemoPostSeed(
        key="found_key",
        owner_key="third_user",
        post_type=PostType.FOUND,
        category=PostCategory.KEY,
        location_text="FAKE DEMO - Main gate bench",
        description_private=(
            "FAKE DEMO FOUND single key with blue tag. "
            "[PRIVATE INFO] Fake tag text DEMO-KEY-7."
        ),
        event_time_start=_dt("2026-07-02T08:40:00"),
    ),
]


def _create_user(session: Session, *, email: str, role: UserRole, locale: Locale) -> User:
    user = User(
        id=_demo_uuid(f"user:{email}"),
        email=email,
        password_hash=hash_password(DEMO_PASSWORD),
        role=role,
        locale=locale,
    )
    session.add(user)
    session.flush()
    return user


def _create_post(session: Session, seed: DemoPostSeed, users: dict[str, User]) -> Post:
    title_public, description_public, _ = build_public_preview(
        post_type=seed.post_type.value,
        category=seed.category.value,
        description_private=seed.description_private,
        location_text=seed.location_text,
        locale="en",
    )
    post = Post(
        id=_demo_uuid(f"post:{seed.key}"),
        owner_user_id=users[seed.owner_key].id,
        post_type=seed.post_type,
        category=seed.category,
        title_public=f"FAKE DEMO - {title_public}",
        description_public=f"FAKE DEMO synthetic post. {description_public}",
        description_private=seed.description_private,
        raw_form_json_private={
            "demo": True,
            "fake_data": True,
            "seed_key": seed.key,
            "notice": "Synthetic Phase 12D demo data only.",
        },
        location_text=seed.location_text,
        location_normalized=Post.compute_location_search(seed.location_text),
        event_time_start=seed.event_time_start,
        event_time_end=None,
        status=PostStatus.ACTIVE,
    )
    session.add(post)
    session.flush()
    return post


def _make_synthetic_public_png(*, label: str, color: tuple[int, int, int]) -> bytes:
    """Create a non-sensitive solid-color PNG for demo Feed thumbnails only.

    Never encodes real or simulated CCCD / student-card personal data.
    """
    image = Image.new("RGB", (320, 200), color=color)
    draw = ImageDraw.Draw(image)
    draw.rectangle((12, 12, 307, 187), outline=(30, 30, 30), width=3)
    draw.text((24, 80), f"FAKE DEMO {label}", fill=(20, 20, 20))
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


# Ordinary non-ID posts that should demonstrate public Feed thumbnails.
# student_card seeds intentionally receive no public images.
_PUBLIC_IMAGE_SEED_KEYS: dict[str, tuple[str, tuple[int, int, int]]] = {
    "lost_wallet": ("WALLET", (210, 180, 140)),
    "found_phone": ("PHONE", (120, 160, 210)),
    "found_key": ("KEY", (160, 200, 150)),
}


def _attach_public_demo_images(session: Session, posts: dict[str, Post], users: dict[str, User]) -> None:
    """Persist safe synthetic public images into normal compose upload storage."""
    owner_by_seed = {seed.key: seed.owner_key for seed in POST_SEEDS}
    for seed_key, (label, color) in _PUBLIC_IMAGE_SEED_KEYS.items():
        post = posts[seed_key]
        png_bytes = _make_synthetic_public_png(label=label, color=color)
        # Stable basename under upload_dir so reseeds replace the same demo files.
        storage_key = f"demo_public_{seed_key}.png"
        save_image_bytes(png_bytes, storage_key)
        session.add(
            PostImage(
                id=_demo_uuid(f"post_image:public:{seed_key}"),
                owner_user_id=users[owner_by_seed[seed_key]].id,
                post_id=post.id,
                storage_key=storage_key,
                original_filename=f"fake-demo-{seed_key}.png",
                content_type="image/png",
                size_bytes=len(png_bytes),
                scope=ImageScope.PUBLIC,
            )
        )
    session.flush()


def reset_database(session: Session) -> None:
    session.execute(text(TRUNCATE_SQL))


def _grant_demo_ai_entitlement(session: Session, users: dict[str, User]) -> None:
    """Grant a bounded synthetic AI entitlement to seeded demo accounts only.

    Does not weaken production governance: ordinary accounts still need a real
    access-code redemption. Plaintext is never printed or exposed via API.
    """
    access_code = AccessCode(
        id=_demo_uuid("access_code:demo_ai_entitlement"),
        code_hash=DEMO_AI_ENTITLEMENT_CODE_HASH,
        label="Local demo AI entitlement (synthetic)",
        daily_call_quota=DEMO_AI_ENTITLEMENT_DAILY_QUOTA,
        active=True,
        expires_at=None,
        max_redemptions=None,
        times_redeemed=0,
    )
    session.add(access_code)
    session.flush()

    for key, user in users.items():
        # Demo user accounts (including admin) can run manual AI demos locally.
        session.add(
            AccessCodeRedemption(
                id=_demo_uuid(f"access_code_redemption:demo_ai:{key}"),
                user_id=user.id,
                access_code_id=access_code.id,
            )
        )
        access_code.times_redeemed += 1
    session.flush()


def seed_demo(session: Session) -> None:
    users = {
        "lost_user": _create_user(session, email=DEMO_EMAILS["lost_user"], role=UserRole.USER, locale=Locale.EN),
        "found_user": _create_user(session, email=DEMO_EMAILS["found_user"], role=UserRole.USER, locale=Locale.VI),
        "third_user": _create_user(session, email=DEMO_EMAILS["third_user"], role=UserRole.USER, locale=Locale.EN),
        "admin": _create_user(session, email=DEMO_EMAILS["admin"], role=UserRole.ADMIN, locale=Locale.EN),
    }

    # Entitled local demo accounts so AI-enabled compose/manual demos are truthful.
    _grant_demo_ai_entitlement(session, users)

    posts = {seed.key: _create_post(session, seed, users) for seed in POST_SEEDS}

    # Ordinary non-ID posts get public thumbnails for Feed/detail demos.
    # student_card seeds intentionally have no public images.
    _attach_public_demo_images(session, posts, users)

    candidate = MatchCandidate(
        id=_demo_uuid("match_candidate:lost_student_card:found_student_card"),
        source_post_id=posts["lost_student_card"].id,
        candidate_post_id=posts["found_student_card"].id,
        score=92.0,
        score_level="high",
        score_breakdown_json={
            "demo": True,
            "category": 30,
            "location": 25,
            "time": 18,
            "keyword": 12,
            "identity": 7,
            "note": "Synthetic high-confidence match-ready pair.",
        },
        system_status="active",
        user_action="started",
    )
    session.add(candidate)
    session.flush()

    match = Match(
        id=_demo_uuid("match:lost_student_card:found_student_card"),
        lost_post_id=posts["lost_student_card"].id,
        found_post_id=posts["found_student_card"].id,
        candidate_id=candidate.id,
        status="active",
        created_by_user_id=users["lost_user"].id,
    )
    session.add(match)
    session.flush()

    conversation = Conversation(id=_demo_uuid("conversation:student_card_match"), match_id=match.id, status="active")
    session.add(conversation)
    session.flush()

    session.add_all(
        [
            Message(
                id=_demo_uuid("message:conversation:system_created"),
                conversation_id=conversation.id,
                sender_user_id=None,
                message_type="system",
                body="FAKE DEMO system message: match conversation created from synthetic seed.",
            ),
            Message(
                id=_demo_uuid("message:conversation:lost_user"),
                conversation_id=conversation.id,
                sender_user_id=users["lost_user"].id,
                message_type="text",
                body="FAKE DEMO: I can verify the seeded item with private details in person.",
            ),
            Message(
                id=_demo_uuid("message:conversation:found_user"),
                conversation_id=conversation.id,
                sender_user_id=users["found_user"].id,
                message_type="text",
                body="FAKE DEMO: Please meet at the library desk for this synthetic demo.",
            ),
        ]
    )

    session.add(
        Notification(
            id=_demo_uuid("notification:found_user:match_started"),
            recipient_user_id=users["found_user"].id,
            actor_user_id=users["lost_user"].id,
            notification_type="match_started",
            entity_type="conversation",
            entity_id=conversation.id,
            title_key="notifications.match_started.title",
            message_key="notifications.match_started.message",
            metadata_json={"demo": True, "match_id": str(match.id), "conversation_id": str(conversation.id)},
        )
    )

    report = Report(
        id=_demo_uuid("report:found_phone:privacy"),
        reporter_user_id=users["third_user"].id,
        post_id=posts["found_phone"].id,
        reason_key=ReportReason.PRIVACY,
        status=ReportStatus.OPEN,
    )
    session.add(report)
    session.flush()

    session.add(
        AuditLog(
            id=_demo_uuid("audit:demo_seed_created"),
            actor_user_id=users["admin"].id,
            action="demo_seed_created",
            entity_type="demo_dataset",
            entity_id=report.id,
            metadata_json={
                "demo": True,
                "phase": "12D",
                "users": sorted(DEMO_EMAILS.values()),
                "posts": sorted(posts.keys()),
            },
        )
    )


def print_inventory(session: Session) -> None:
    users = session.query(User).order_by(User.email).all()
    posts = session.query(Post).order_by(Post.created_at, Post.title_public).all()
    candidates = session.query(MatchCandidate).all()
    matches = session.query(Match).all()
    conversations = session.query(Conversation).all()
    reports = session.query(Report).all()

    print("Phase 12D demo seed inventory")
    print(f"users={len(users)} posts={len(posts)} candidates={len(candidates)} matches={len(matches)} conversations={len(conversations)} reports={len(reports)}")
    for user in users:
        print(f"user email={user.email} role={user.role.value} locale={user.locale.value}")
    for post in posts:
        print(
            "post "
            f"id={post.id} type={post.post_type.value} category={post.category.value} "
            f"status={post.status.value} title={post.title_public}"
        )
    for report in reports:
        print(f"report id={report.id} post_id={report.post_id} reason={report.reason_key.value} status={report.status.value}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed deterministic synthetic Phase 12D demo data.")
    parser.add_argument("--reset", action="store_true", help="Destructively reset app data and seed demo data.")
    parser.add_argument("--list", action="store_true", help="Print current demo inventory without modifying data.")
    args = parser.parse_args()

    if not args.reset and not args.list:
        parser.error("choose --reset to reseed or --list to inspect current data")

    with SessionLocal() as session:
        if args.reset:
            reset_database(session)
            seed_demo(session)
            session.commit()
            print("Phase 12D demo seed complete.")
            print(f"password={DEMO_PASSWORD}")
        print_inventory(session)


if __name__ == "__main__":
    main()
