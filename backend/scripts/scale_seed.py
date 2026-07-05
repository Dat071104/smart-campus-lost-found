"""Deterministic local SCALE seed for Phase 13S-A.

This script is intentionally destructive only when called with ``--reset``.
It truncates app data tables, then creates a larger synthetic dataset (many
users, many posts) for demo/perf work. All data is fake and marked as demo.

This is a separate, independent seed from ``demo_seed.py`` (Phase 12D). It
does not touch the fixed 4-user/5-post 12D state definitions; running this
script's ``--reset`` replaces whatever is currently in the database, and you
can restore the 12D state afterward with ``python scripts/demo_seed.py --reset``.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid5

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app as _app  # noqa: F401  (forces full model registry to load)
from app.models.enums import Locale, PostCategory, PostStatus, PostType, UserRole
from app.models.post import Post
from app.models.user import User
from app.services.sanitizer import build_public_preview

SCALE_PASSWORD = "DemoPassword123!"
SCALE_NAMESPACE = UUID("2e9a1cf1-4b3d-4b6e-9a90-6a2f7c1d3e45")

LOCATIONS = [
    "FAKE DEMO - Library service desk",
    "FAKE DEMO - Cafeteria cashier",
    "FAKE DEMO - Building B lobby",
    "FAKE DEMO - Main gate bench",
    "FAKE DEMO - Gymnasium entrance",
    "FAKE DEMO - Parking lot C",
    "FAKE DEMO - Student affairs office",
    "FAKE DEMO - Lecture hall 3",
]

CATEGORIES = list(PostCategory)
POST_TYPES = list(PostType)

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
  users
RESTART IDENTITY CASCADE
"""


def _demo_uuid(name: str) -> UUID:
    return uuid5(SCALE_NAMESPACE, f"campus-lost-found-phase13s-a:{name}")


def _dt(offset_hours: int) -> datetime:
    base = datetime(2026, 7, 1, 8, 0, 0, tzinfo=timezone.utc)
    return base + timedelta(hours=offset_hours)


def _user_email(index: int) -> str:
    return f"demo-scale-user-{index:02d}@example.com"


def _create_user(session: Session, *, index: int) -> User:
    email = _user_email(index)
    locale = Locale.EN if index % 2 == 0 else Locale.VI
    role = UserRole.ADMIN if index == 0 else UserRole.USER
    user = User(
        id=_demo_uuid(f"user:{email}"),
        email=email,
        password_hash=hash_password(SCALE_PASSWORD),
        role=role,
        locale=locale,
    )
    session.add(user)
    session.flush()
    return user


def _create_post(session: Session, *, index: int, owner: User, users_count: int) -> Post:
    post_type = POST_TYPES[index % len(POST_TYPES)]
    category = CATEGORIES[index % len(CATEGORIES)]
    location_text = LOCATIONS[index % len(LOCATIONS)]

    description_private = (
        f"FAKE DEMO {post_type.value.upper()} synthetic item #{index:03d} in category "
        f"{category.value}.\n\n[PRIVATE INFO] Fake owner marker DEMO-SCALE-{index:04d}, "
        f"fake phone 09000{index:05d}."
    )

    title_public, description_public, _ = build_public_preview(
        post_type=post_type.value,
        category=category.value,
        description_private=description_private,
        location_text=location_text,
        locale="en" if index % 2 == 0 else "vi",
    )

    post = Post(
        id=_demo_uuid(f"post:{index:04d}"),
        owner_user_id=owner.id,
        post_type=post_type,
        category=category,
        title_public=f"FAKE DEMO - {title_public}",
        description_public=f"FAKE DEMO synthetic post. {description_public}",
        description_private=description_private,
        raw_form_json_private={
            "demo": True,
            "fake_data": True,
            "seed_key": f"scale:{index:04d}",
            "notice": "Synthetic Phase 13S-A scale seed data only.",
        },
        location_text=location_text,
        location_normalized=Post.compute_location_search(location_text),
        event_time_start=_dt(index * 3),
        event_time_end=None,
        status=PostStatus.ACTIVE,
    )
    session.add(post)
    session.flush()
    return post


def reset_database(session: Session) -> None:
    session.execute(text(TRUNCATE_SQL))


def seed_scale(session: Session, *, num_users: int, num_posts: int) -> None:
    users = [_create_user(session, index=i) for i in range(num_users)]

    for i in range(num_posts):
        owner = users[i % num_users]
        _create_post(session, index=i, owner=owner, users_count=num_users)


def print_inventory(session: Session) -> None:
    users = session.query(User).order_by(User.email).all()
    posts = session.query(Post).order_by(Post.created_at, Post.title_public).all()
    active_posts = [p for p in posts if p.status == PostStatus.ACTIVE]
    fake_marked_posts = [p for p in posts if "FAKE DEMO" in p.title_public]
    demo_marked_posts = [p for p in posts if (p.raw_form_json_private or {}).get("demo") is True]

    type_counts: dict[str, int] = {}
    category_counts: dict[str, int] = {}
    for post in posts:
        type_counts[post.post_type.value] = type_counts.get(post.post_type.value, 0) + 1
        category_counts[post.category.value] = category_counts.get(post.category.value, 0) + 1

    print("Phase 13S-A scale seed inventory")
    print(
        f"users={len(users)} posts={len(posts)} active_posts={len(active_posts)} "
        f"fake_marked_posts={len(fake_marked_posts)} demo_marked_posts={len(demo_marked_posts)}"
    )
    print(f"post_type_counts={type_counts}")
    print(f"post_category_counts={category_counts}")
    for user in users:
        print(f"user email={user.email} role={user.role.value} locale={user.locale.value}")
    for post in posts:
        print(
            "post "
            f"id={post.id} type={post.post_type.value} category={post.category.value} "
            f"status={post.status.value} title={post.title_public}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed deterministic synthetic Phase 13S-A scale demo data.")
    parser.add_argument("--reset", action="store_true", help="Destructively reset app data and seed scale data.")
    parser.add_argument("--list", action="store_true", help="Print current scale inventory without modifying data.")
    parser.add_argument("--posts", type=int, default=50, help="Number of active posts to seed (default 50).")
    parser.add_argument("--users", type=int, default=12, help="Number of users to seed (default 12).")
    args = parser.parse_args()

    if not args.reset and not args.list:
        parser.error("choose --reset to reseed or --list to inspect current data")

    if args.users < 1:
        parser.error("--users must be at least 1")
    if args.posts < 1:
        parser.error("--posts must be at least 1")

    with SessionLocal() as session:
        if args.reset:
            reset_database(session)
            seed_scale(session, num_users=args.users, num_posts=args.posts)
            session.commit()
            print("Phase 13S-A scale seed complete.")
            print(f"password={SCALE_PASSWORD}")
        print_inventory(session)


if __name__ == "__main__":
    main()
