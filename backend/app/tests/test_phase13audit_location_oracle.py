"""Full-submission audit regression: public feed location filter must not leak PII.

Audit FAIL #1 (2026-07-05): the public feed `?location=` filter searched the raw
`location_text` column. Even though the response masks the location, an attacker
could confirm an unmasked *structured* PII value (phone, student/citizen ID,
license, email) via a hit/miss oracle: query a guessed raw value and see whether
any post comes back.

Fix: the filter rejects any location query for which `contains_raw_pii` is true
(returns no rows), so structured PII can never be probed. Non-PII location terms
still match normally on the lowercased location. We match a lowercased column,
never the raw one, so casing cannot distinguish rows either.
"""
from __future__ import annotations

RAW_PHONE = "0938123432"
RAW_LICENSE = "59A1-12345"
RAW_STUDENT_ID = "2251120345"
RAW_EMAIL = "nguyenvana@student.edu.vn"


def _publish_post_with_location(client, auth_headers, *, location_text: str) -> str:
    payload = {
        "post_type": "lost",
        "category": "wallet",
        "description": "Mat vi mau den gan khu nha xe.",
        "location_text": location_text,
        "event_time_start": "2026-06-22T08:00:00+07:00",
        "event_time_end": "2026-06-22T12:00:00+07:00",
    }
    draft_res = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
    assert draft_res.status_code == 201, draft_res.text
    post_id = draft_res.json()["id"]

    preview_res = client.post(f"/api/v1/posts/drafts/{post_id}/preview", headers=auth_headers)
    assert preview_res.status_code == 200, preview_res.text
    preview_token = preview_res.json()["preview_token"]

    publish_res = client.post(
        f"/api/v1/posts/drafts/{post_id}/publish",
        json={"confirm": True, "preview_token": preview_token},
        headers=auth_headers,
    )
    assert publish_res.status_code == 200, publish_res.text
    return post_id


def test_structured_pii_location_query_returns_no_oracle(client, auth_headers):
    """A query containing raw structured PII must never confirm a post."""
    post_id = _publish_post_with_location(
        client,
        auth_headers,
        location_text=f"Nha xe B, SDT {RAW_PHONE} bien so {RAW_LICENSE} MSSV {RAW_STUDENT_ID}",
    )

    for probe in (RAW_PHONE, RAW_LICENSE, RAW_STUDENT_ID, RAW_EMAIL):
        res = client.get("/api/v1/posts", params={"location": probe})
        assert res.status_code == 200, res.text
        ids = [item["id"] for item in res.json()["items"]]
        assert post_id not in ids, f"PII oracle: probe {probe!r} confirmed the post"
        # The raw values must never appear in the response body either.
        assert RAW_PHONE not in res.text
        assert RAW_LICENSE not in res.text
        assert RAW_STUDENT_ID not in res.text


def test_non_pii_location_term_still_matches(client, auth_headers):
    """Legitimate non-PII location search must keep working (incl. Title Case)."""
    post_id = _publish_post_with_location(
        client, auth_headers, location_text="Library Main Floor"
    )

    for term in ("library", "Library", "main floor", "LIBRARY MAIN"):
        res = client.get("/api/v1/posts", params={"location": term})
        assert res.status_code == 200, res.text
        ids = [item["id"] for item in res.json()["items"]]
        assert post_id in ids, f"Non-PII location term {term!r} should still match"


def test_public_feed_body_never_contains_raw_pii_from_location(client, auth_headers):
    """Belt-and-suspenders: the public feed body masks PII in the location."""
    _publish_post_with_location(
        client, auth_headers, location_text=f"Nha xe B, SDT {RAW_PHONE}"
    )
    res = client.get("/api/v1/posts")
    assert res.status_code == 200, res.text
    assert RAW_PHONE not in res.text
