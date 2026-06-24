from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from app.models.post import Post
from app.services.sanitizer import sanitize_text

EMBEDDING_DIMENSION = 384

_PHRASE_SYNONYMS: tuple[tuple[str, str], ...] = (
    ("the sinh vien", "student_card"),
    ("thẻ sinh viên", "student_card"),
    ("student card", "student_card"),
    ("campus card", "student_card"),
    ("id card", "student_card"),
    ("vi tien", "wallet"),
    ("vi da", "wallet"),
    ("can tin", "canteen"),
    ("cang tin", "canteen"),
    ("nha xe", "parking"),
    ("bai gui xe", "parking"),
    ("parking lot", "parking"),
    ("dien thoai", "phone"),
    ("smart phone", "phone"),
    ("smartphone", "phone"),
    ("xe may", "motorbike"),
    ("xe dap", "bicycle"),
)

_TOKEN_SYNONYMS = {
    "mssv": "student_id",
    "sv": "student",
    "the": "card",
    "canteen": "canteen",
    "wallets": "wallet",
    "phones": "phone",
    "cards": "card",
}

_STOPWORDS = {
    "title",
    "description",
    "category",
    "location",
    "lost",
    "found",
    "item",
    "items",
    "public",
}


class EmbeddingProvider(Protocol):
    def generate_embedding(self, text: str) -> list[float]:
        ...


def _normalize_text(text: str | None) -> str:
    safe_text = sanitize_text(text) or ""
    normalized = unicodedata.normalize("NFKD", safe_text)
    normalized = "".join(
        char for char in normalized
        if unicodedata.category(char) != "Mn"
    )
    normalized = normalized.lower().replace("-", " ").replace("/", " ")
    normalized = re.sub(r"[^a-z0-9_\s]", " ", normalized)
    return " ".join(normalized.split())


def _canonicalize_text(text: str) -> str:
    canonical = f" {text} "
    for source, target in _PHRASE_SYNONYMS:
        canonical = re.sub(
            rf"\b{re.escape(_normalize_text(source))}\b",
            target,
            canonical,
        )
    return " ".join(canonical.split())


def _tokenize(text: str) -> list[str]:
    canonical = _canonicalize_text(_normalize_text(text))
    tokens: list[str] = []
    for raw_token in canonical.split():
        token = _TOKEN_SYNONYMS.get(raw_token, raw_token)
        if token in _STOPWORDS:
            continue
        if len(token) < 2:
            continue
        tokens.append(token)
    return tokens


def _hash_bucket(feature: str) -> tuple[int, float]:
    digest = hashlib.sha256(feature.encode("utf-8")).digest()
    index = int.from_bytes(digest[:4], "big") % EMBEDDING_DIMENSION
    sign = 1.0 if digest[4] % 2 == 0 else -1.0
    return index, sign


def _safe_public_text(value: str | None) -> str | None:
    safe_value = sanitize_text(value)
    if not safe_value:
        return None
    compact = " ".join(safe_value.split())
    return compact or None


@dataclass(frozen=True)
class DeterministicLocalEmbeddingProvider:
    dimension: int = EMBEDDING_DIMENSION

    def generate_embedding(self, text: str) -> list[float]:
        try:
            tokens = _tokenize(text)
        except Exception:
            tokens = []

        if not tokens:
            tokens = ["__empty__"]

        token_counts = Counter(tokens)
        vector = [0.0] * self.dimension

        for token, count in token_counts.items():
            weight = 1.0 + (count - 1) * 0.1
            index, sign = _hash_bucket(f"tok:{token}")
            vector[index] += sign * weight

        for left, right in zip(tokens, tokens[1:]):
            index, sign = _hash_bucket(f"bigram:{left}|{right}")
            vector[index] += sign * 0.35

        for token in tokens:
            padded = f"^{token}$"
            if len(padded) < 4:
                continue
            for start in range(len(padded) - 2):
                trigram = padded[start:start + 3]
                index, sign = _hash_bucket(f"char3:{trigram}")
                vector[index] += sign * 0.1

        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0.0:
            fallback = [0.0] * self.dimension
            fallback[0] = 1.0
            return fallback

        return [round(value / norm, 8) for value in vector]


def get_post_embedding_text(post: Post) -> str:
    category = getattr(post, "category", None)
    category_value = category.value if hasattr(category, "value") else str(category or "")

    try:
        location_public = getattr(post, "location_public", None)
    except Exception:
        location_public = None

    parts: list[str] = []
    field_values = (
        ("title", _safe_public_text(getattr(post, "title_public", None))),
        ("description", _safe_public_text(getattr(post, "description_public", None))),
        ("category", _safe_public_text(category_value.replace("_", " "))),
        ("location", _safe_public_text(location_public)),
    )

    for label, value in field_values:
        if value:
            parts.append(f"{label}: {value}")

    if not parts:
        parts.append("category: other")

    return "\n".join(parts)


@lru_cache(maxsize=1)
def get_embedding_provider() -> EmbeddingProvider:
    return DeterministicLocalEmbeddingProvider()
