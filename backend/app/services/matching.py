from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.models.enums import PostStatus, PostType
from app.models.post import Post
from app.models.match_candidate import MatchCandidate
from app.services.embeddings import (
    EMBEDDING_DIMENSION,
    get_embedding_provider,
    get_post_embedding_text,
)


def normalize_str(s: str | None) -> str:
    if not s:
        return ""
    # lowercase
    s = s.lower()
    # remove diacritics
    s = "".join(
        c for c in unicodedata.normalize("NFD", s)
        if unicodedata.category(c) != "Mn"
    )
    # replace non-alphanumeric with spaces
    s = re.sub(r"[^\w\s]", " ", s)
    # normalize whitespace
    return " ".join(s.split())


def extract_pii(text: str | None, raw_json: dict | None = None) -> dict[str, set[str]]:
    res = {
        "phones": set(),
        "student_ids": set(),
        "emails": set(),
        "license_plates": set()
    }

    combined = text or ""
    if raw_json:
        import json
        try:
            combined += "\n" + json.dumps(raw_json)
        except Exception:
            pass

    if not combined:
        return res

    text_clean = combined.lower()

    # Phone numbers (e.g. 0938123432)
    phones = re.findall(r"\b0[35789]\d{8}\b|\b02\d{9}\b", text_clean)
    for p in phones:
        res["phones"].add(p)

    # Emails (e.g. nguyenvana@student.edu.vn)
    emails = re.findall(r"\b[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}\b", text_clean)
    for e in emails:
        res["emails"].add(e)

    # Student IDs (e.g. 2251120345)
    student_ids = re.findall(r"\b\d{10}\b", text_clean)
    for s in student_ids:
        res["student_ids"].add(s)

    # License plates (e.g. 59A1-12345)
    plates = re.findall(r"\b\d{2}[a-z]\d[-. ]?\d{4,5}\b", text_clean)
    for pl in plates:
        normalized_pl = re.sub(r"[-. ]", "", pl)
        res["license_plates"].add(normalized_pl)

    return res


def passes_hard_filters(source: Post, candidate: Post) -> bool:
    # 1. Type check: lost matches found only, found matches lost only
    if source.post_type == candidate.post_type:
        return False

    # 2. Exclude same user
    if source.owner_user_id == candidate.owner_user_id:
        return False

    # 3. Both posts must be active (returned/hidden/expired/draft posts are excluded)
    if source.status != PostStatus.ACTIVE or candidate.status != PostStatus.ACTIVE:
        return False

    # 4. Category must be compatible (must match exactly)
    if source.category != candidate.category:
        return False

    # 5. Time window check: if both have times, difference must be <= 7 days (168 hours)
    if source.event_time_start and source.event_time_end and candidate.event_time_start and candidate.event_time_end:
        # Interval overlap / distance check
        s1, e1 = source.event_time_start, source.event_time_end
        s2, e2 = candidate.event_time_start, candidate.event_time_end

        # Ensure start <= end
        if e1 < s1:
            s1, e1 = e1, s1
        if e2 < s2:
            s2, e2 = e2, s2

        # Overlaps if max(s1, s2) <= min(e1, e2)
        overlaps = max(s1, s2) <= min(e1, e2)
        if not overlaps:
            if e1 < s2:
                diff = s2 - e1
            else:
                diff = s1 - e2
            diff_hours = diff.total_seconds() / 3600.0
            if diff_hours > 168.0:
                return False

    return True


def calculate_category_score(source: Post, candidate: Post) -> float:
    return 100.0 if source.category == candidate.category else 0.0


def calculate_location_score(source: Post, candidate: Post) -> float:
    loc1 = normalize_str(source.location_text)
    loc2 = normalize_str(candidate.location_text)

    if not loc1 or not loc2:
        return 0.0

    if loc1 == loc2:
        return 100.0

    # Substring check
    if len(loc1) > 3 and len(loc2) > 3:
        if loc1 in loc2 or loc2 in loc1:
            return 50.0

    # Token check
    words1 = set(loc1.split())
    words2 = set(loc2.split())
    # filter short words
    words1 = {w for w in words1 if len(w) >= 3}
    words2 = {w for w in words2 if len(w) >= 3}
    if words1 & words2:
        return 50.0

    return 0.0


def calculate_time_score(source: Post, candidate: Post) -> float:
    if not (source.event_time_start and source.event_time_end and candidate.event_time_start and candidate.event_time_end):
        # Default if time is not fully specified on both
        return 50.0

    s1, e1 = source.event_time_start, source.event_time_end
    s2, e2 = candidate.event_time_start, candidate.event_time_end

    if e1 < s1:
        s1, e1 = e1, s1
    if e2 < s2:
        s2, e2 = e2, s2

    overlaps = max(s1, s2) <= min(e1, e2)
    if overlaps:
        return 100.0

    if e1 < s2:
        diff = s2 - e1
    else:
        diff = s1 - e2

    diff_hours = diff.total_seconds() / 3600.0
    if diff_hours <= 24.0:
        return 100.0
    elif diff_hours <= 72.0:
        return 80.0
    elif diff_hours <= 168.0:
        return 50.0
    else:
        return 0.0


def calculate_keyword_score(source: Post, candidate: Post) -> float:
    # Combine public fields
    text1 = f"{source.title_public or ''} {source.description_public or ''}"
    text2 = f"{candidate.title_public or ''} {candidate.description_public or ''}"

    norm1 = normalize_str(text1)
    norm2 = normalize_str(text2)

    words1 = set(w for w in norm1.split() if len(w) >= 3)
    words2 = set(w for w in norm2.split() if len(w) >= 3)

    # Filter out system boilerplate words
    boilerplate = {"private", "info"}
    words1 = words1 - boilerplate
    words2 = words2 - boilerplate

    intersection = words1 & words2
    count = len(intersection)

    if count >= 3:
        return 100.0
    elif count == 2:
        return 80.0
    elif count == 1:
        return 40.0
    else:
        return 0.0


def calculate_identity_score(source: Post, candidate: Post) -> float:
    # Scan private fields (description_private & private_identifying_info & raw_form_json_private)
    pii1 = extract_pii(source.description_private, source.raw_form_json_private)
    pii2 = extract_pii(candidate.description_private, candidate.raw_form_json_private)

    # Check for direct matches
    has_any_pii_source = any(pii1.values())
    has_any_pii_candidate = any(pii2.values())

    if not has_any_pii_source or not has_any_pii_candidate:
        return 50.0  # Default neutral score

    # Check if there is overlap in any PII type
    has_overlap_type = False
    has_match = False
    has_mismatch = False

    for key in ["phones", "student_ids", "emails", "license_plates"]:
        set1 = pii1[key]
        set2 = pii2[key]
        if set1 and set2:
            has_overlap_type = True
            if set1 & set2:
                has_match = True
            else:
                has_mismatch = True

    if has_match:
        return 100.0
    if has_mismatch:
        return 0.0

    return 50.0


def calculate_semantic_score(source: Post, candidate: Post) -> float | None:
    if source.embedding is None or candidate.embedding is None:
        return None
    try:
        v1 = [float(x) for x in source.embedding]
        v2 = [float(x) for x in candidate.embedding]
        if len(v1) != EMBEDDING_DIMENSION or len(v2) != EMBEDDING_DIMENSION:
            return None
        dot = sum(a * b for a, b in zip(v1, v2))
        return float(round(max(0.0, dot) * 100.0, 2))
    except Exception:
        return None


def ensure_post_embedding(post: Post, db: Session | None = None) -> list[float] | None:
    if post.embedding is not None:
        return post.embedding
    if post.status != PostStatus.ACTIVE:
        return None
    try:
        provider = get_embedding_provider()
        emb_text = get_post_embedding_text(post)
        embedding = [float(value) for value in provider.generate_embedding(emb_text)]
        if len(embedding) != EMBEDDING_DIMENSION:
            return None
        post.embedding = embedding
        if db:
            db.add(post)
        return post.embedding
    except Exception:
        return None


def calculate_match_score(source: Post, candidate: Post, semantic_score: float | None = None) -> float:
    cat = calculate_category_score(source, candidate)
    loc = calculate_location_score(source, candidate)
    t_score = calculate_time_score(source, candidate)
    kw = calculate_keyword_score(source, candidate)
    identity = calculate_identity_score(source, candidate)

    if semantic_score is not None:
        # Category weight 0.3, location 0.2, time 0.15, keyword 0.1, semantic 0.15, identity 0.1
        total = cat * 0.3 + loc * 0.2 + t_score * 0.15 + kw * 0.1 + semantic_score * 0.15 + identity * 0.1
    else:
        # Fallback to Phase 06 rule-based matching weights
        total = cat * 0.3 + loc * 0.25 + t_score * 0.2 + kw * 0.15 + identity * 0.1

    return float(round(total, 2))


def score_to_level(score: float) -> str:
    if score < 50.0:
        return "ignored"
    elif score < 70.0:
        return "weak"
    elif score < 85.0:
        return "medium"
    else:
        return "high"


def _score_breakdown(source: Post, candidate: Post, semantic_score: float | None) -> dict:
    breakdown = {
        "category_score": calculate_category_score(source, candidate),
        "location_score": calculate_location_score(source, candidate),
        "time_score": calculate_time_score(source, candidate),
        "keyword_score": calculate_keyword_score(source, candidate),
        "identity_score_if_available": calculate_identity_score(source, candidate),
    }
    if semantic_score is not None:
        breakdown["semantic_score"] = semantic_score
    return breakdown


def _semantic_score_for_pair(
    source: Post,
    candidate: Post,
    *,
    persist_embeddings: bool,
    db: Session | None,
) -> float | None:
    """Optional semantic component. Preview path never persists embeddings."""
    from app.core.config import get_settings

    settings = get_settings()
    if not settings.enable_semantic_matching:
        return None
    try:
        if persist_embeddings and db is not None:
            ensure_post_embedding(source, db)
            ensure_post_embedding(candidate, db)
        else:
            # In-memory only for virtual source; reuse existing candidate vectors only.
            ensure_post_embedding(source, None)
            if candidate.embedding is None:
                return None
        return calculate_semantic_score(source, candidate)
    except Exception:
        import logging

        logging.getLogger(__name__).exception("Error in semantic scoring:")
        return None


class MatchingService:
    @staticmethod
    def run_candidate_generation(db: Session, source_post: Post) -> int:
        if source_post.status != PostStatus.ACTIVE:
            return 0

        # Find potential active candidates of opposite type
        opposite_type = PostType.FOUND if source_post.post_type == PostType.LOST else PostType.LOST
        candidates = db.query(Post).filter(
            and_(
                Post.post_type == opposite_type,
                Post.status == PostStatus.ACTIVE,
                Post.owner_user_id != source_post.owner_user_id,
                Post.category == source_post.category
            )
        ).all()

        generated_count = 0

        for cand in candidates:
            if not passes_hard_filters(source_post, cand):
                continue

            semantic_score = _semantic_score_for_pair(
                source_post, cand, persist_embeddings=True, db=db
            )

            score = calculate_match_score(source_post, cand, semantic_score)
            if score < 50.0:
                # threshold policy: ignore / do not create candidate if < 50
                continue

            score_level = score_to_level(score)
            breakdown = _score_breakdown(source_post, cand, semantic_score)

            # Idempotent write
            mc = db.query(MatchCandidate).filter(
                and_(
                    MatchCandidate.source_post_id == source_post.id,
                    MatchCandidate.candidate_post_id == cand.id
                )
            ).first()

            if mc:
                mc.score = score
                mc.score_level = score_level
                mc.score_breakdown_json = breakdown
                mc.system_status = "active"
            else:
                mc = MatchCandidate(
                    source_post_id=source_post.id,
                    candidate_post_id=cand.id,
                    score=score,
                    score_level=score_level,
                    score_breakdown_json=breakdown,
                    system_status="active"
                )
                db.add(mc)

            generated_count += 1

        db.commit()
        return generated_count

    @staticmethod
    def run_match_preview(
        db: Session,
        *,
        owner_user_id,
        post_type: PostType,
        category,
        description: str | None = None,
        location_text: str | None = None,
        event_time_start: datetime | None = None,
        event_time_end: datetime | None = None,
        locale: str = "en",
    ) -> list[dict]:
        """Deterministic match preview against active posts without draft/publish.

        Builds a transient virtual source post (not persisted) and reuses the same
        hard filters, score components, and thresholds as run_candidate_generation.
        Does not create match_candidates rows, matches, or conversations.
        Private fields are never accepted or scored from caller input.
        """
        from app.services.sanitizer import build_public_preview

        post_type_value = post_type.value if hasattr(post_type, "value") else str(post_type)
        category_value = category.value if hasattr(category, "value") else str(category)
        title_public, description_public, _location_public = build_public_preview(
            post_type_value,
            category_value,
            description,
            location_text,
            locale=locale,
        )

        # Transient source: ACTIVE so hard filters apply; no private fields.
        source_post = Post(
            owner_user_id=owner_user_id,
            post_type=post_type,
            category=category,
            title_public=title_public or f"[{post_type_value}] {category_value}",
            description_public=description_public,
            description_private=None,
            raw_form_json_private=None,
            location_text=location_text,
            location_normalized=Post.compute_location_search(location_text),
            event_time_start=event_time_start,
            event_time_end=event_time_end,
            status=PostStatus.ACTIVE,
        )

        opposite_type = PostType.FOUND if source_post.post_type == PostType.LOST else PostType.LOST
        candidates = (
            db.query(Post)
            .filter(
                and_(
                    Post.post_type == opposite_type,
                    Post.status == PostStatus.ACTIVE,
                    Post.owner_user_id != owner_user_id,
                    Post.category == source_post.category,
                )
            )
            .all()
        )

        results: list[dict] = []
        for cand in candidates:
            if not passes_hard_filters(source_post, cand):
                continue

            semantic_score = _semantic_score_for_pair(
                source_post, cand, persist_embeddings=False, db=None
            )
            score = calculate_match_score(source_post, cand, semantic_score)
            if score < 50.0:
                continue

            results.append(
                {
                    "candidate_post_id": cand.id,
                    "score": score,
                    "score_level": score_to_level(score),
                    "score_breakdown_json": _score_breakdown(source_post, cand, semantic_score),
                    "candidate_post": cand,
                }
            )

        results.sort(key=lambda item: item["score"], reverse=True)
        return results
