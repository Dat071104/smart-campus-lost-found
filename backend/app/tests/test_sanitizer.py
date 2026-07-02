from __future__ import annotations

import pytest

from app.services.sanitizer import (
    build_public_preview,
    mask_basic_full_name,
    mask_citizen_id,
    mask_email,
    mask_license_plate,
    mask_phone,
    mask_student_id,
    sanitize_text,
)

REQUIRED_EXAMPLES = [
    ("0938123432", "093 *** **32"),
    ("079203004525", "079******525"),
    ("2251120345", "225****345"),
    ("nguyenvana@student.edu.vn", "n***a@student.edu.vn"),
    ("59A1-12345", "59A1-***45"),
    ("Nguy\u1ec5n V\u0103n An", "N**** V**** A"),
]


@pytest.mark.parametrize("raw, expected", REQUIRED_EXAMPLES)
def test_exact_required_examples(raw, expected):
    if "@" in raw:
        assert mask_email(raw) == expected
    elif raw.startswith("59A1"):
        assert mask_license_plate(raw) == expected
    elif len(raw) == 12 and raw.isdigit():
        assert mask_citizen_id(raw) == expected
    elif len(raw) == 10 and raw.isdigit() and raw.startswith("0"):
        assert mask_phone(raw) == expected
    elif len(raw) == 10 and raw.isdigit() and not raw.startswith("0"):
        assert mask_student_id(raw) == expected
    else:
        assert mask_basic_full_name(raw) == expected


PHONE_TESTS = [
    ("0938123432", "093 *** **32"),
    ("0938-123-432", "093 *** **32"),
    ("0938.123.432", "093 *** **32"),
    ("0938 123 432", "093 *** **32"),
    ("+84938123432", "093 *** **32"),
    ("84938123432", "093 *** **32"),
    ("0901234567", "090 *** **67"),
    ("0987654321", "098 *** **21"),
    ("0355555555", "035 *** **55"),
    ("0888888888", "088 *** **88"),
]


@pytest.mark.parametrize("raw, expected", PHONE_TESTS)
def test_mask_phone(raw, expected):
    assert mask_phone(raw) == expected


STUDENT_ID_TESTS = [
    ("2251120345", "225****345"),
    ("225-112-0345", "225****345"),
    ("18120345", "18****45"),
    ("20261122", "20****22"),
    ("52000888", "52****88"),
    ("2011034526", "201****526"),
    ("1234567890", "123****890"),
    ("9999999999", "999****999"),
]


@pytest.mark.parametrize("raw, expected", STUDENT_ID_TESTS)
def test_mask_student_id(raw, expected):
    assert mask_student_id(raw) == expected


CITIZEN_ID_TESTS = [
    ("079203004525", "079******525"),
    ("079-203-004-525", "079******525"),
    ("001099123456", "001******456"),
    ("123456789012", "123******012"),
    ("012345678901", "012******901"),
    ("079203000000", "079******000"),
    ("111222333444", "111******444"),
    ("999888777666", "999******666"),
]


@pytest.mark.parametrize("raw, expected", CITIZEN_ID_TESTS)
def test_mask_citizen_id(raw, expected):
    assert mask_citizen_id(raw) == expected


EMAIL_TESTS = [
    ("nguyenvana@student.edu.vn", "n***a@student.edu.vn"),
    ("test.user@gmail.com", "t***r@gmail.com"),
    ("abc@hcmut.edu.vn", "a***c@hcmut.edu.vn"),
    ("a@b.com", "*@b.com"),
    ("me@domain.com", "m***e@domain.com"),
    ("john_doe@yahoo.co.uk", "j***e@yahoo.co.uk"),
    ("admin.lostfound@campus.vn", "a***d@campus.vn"),
    ("12345@student.hcmus.edu.vn", "1***5@student.hcmus.edu.vn"),
]


@pytest.mark.parametrize("raw, expected", EMAIL_TESTS)
def test_mask_email(raw, expected):
    assert mask_email(raw) == expected


LICENSE_PLATE_TESTS = [
    ("59A1-12345", "59A1-***45"),
    ("59A1-123.45", "59A1-***.45"),
    ("59-A1 123.45", "59-A1 ***.45"),
    ("29U-5678", "29U-**78"),
    ("43A-1234", "43A-**34"),
    ("59F1-99999", "59F1-***99"),
    ("72H1-123.45", "72H1-***.45"),
    ("30K-123.45", "30K-***.45"),
]


@pytest.mark.parametrize("raw, expected", LICENSE_PLATE_TESTS)
def test_mask_license_plate(raw, expected):
    assert mask_license_plate(raw) == expected


NAME_TESTS = [
    ("Nguy\u1ec5n V\u0103n An", "N**** V**** A"),
    ("L\u00ea Th\u1ecb B\u00ecnh", "L T**** B****"),
    ("Tr\u1ea7n V\u0103n C\u01b0\u1eddng", "T**** V**** C****"),
    ("V\u00f5 V\u0103n D\u0169ng", "V V**** D****"),
    ("Phan Huy", "P**** H****"),
    ("L\u00ea An", "L A"),
    ("Ho\u00e0ng Th\u1ecb Minh Th\u01b0", "H**** T**** M**** T****"),
    ("Nguy\u1ec5n Ho\u00e0ng Nam Anh", "N**** H**** N**** A****"),
]


@pytest.mark.parametrize("raw, expected", NAME_TESTS)
def test_mask_basic_full_name(raw, expected):
    assert mask_basic_full_name(raw) == expected


SANITIZE_TEXT_TESTS = [
    (
        "Toi ten la Nguy\u1ec5n V\u0103n An, hoc lop \u0111\u1ea1i h\u1ecdc. SDT: 0938123432",
        "Toi ten la N**** V**** A, hoc lop \u0111\u1ea1i h\u1ecdc. SDT: 093 *** **32",
    ),
    (
        "Nh\u1eb7t \u0111\u01b0\u1ee3c vi cua ban Nguy\u1ec5n V\u0103n An, MSSV: 2251120345",
        "Nh\u1eb7t \u0111\u01b0\u1ee3c vi cua ban N**** V**** A, MSSV: 225****345",
    ),
    (
        "Lien he qua email nguyenvana@student.edu.vn ho\u1eb7c bi\u1ec3n s\u1ed1 xe 59A1-12345",
        "Lien he qua email n***a@student.edu.vn ho\u1eb7c bi\u1ec3n s\u1ed1 xe 59A1-***45",
    ),
    (
        "\u0110ay la van ban binh thuong khong co PII gi ca.",
        "\u0110ay la van ban binh thuong khong co PII gi ca.",
    ),
    (
        "Sinh Vi\u00ean co the len Th\u01b0 Vi\u1ec7n luc 8h sang.",
        "Sinh Vi\u00ean co the len Th\u01b0 Vi\u1ec7n luc 8h sang.",
    ),
    (
        "Toi \u0111i qua H\u1ed3 B\u01a1i gap anh L\u00ea Th\u1ecb B\u00ecnh \u0111i Xe May bien 59A1-12345.",
        "Toi \u0111i qua H\u1ed3 B\u01a1i gap anh L T**** B**** \u0111i Xe May bien 59A1-***45.",
    ),
    (
        "M\u1ea5t the sinh vien tai C\u1ed5ng Tr\u01b0\u1eddng gan C\u0103ng Tin.",
        "M\u1ea5t the sinh vien tai C\u1ed5ng Tr\u01b0\u1eddng gan C\u0103ng Tin.",
    ),
    (
        "Co chiec xe dap hieu Martin va binh nuoc mau xanh.",
        "Co chiec xe dap hieu Martin va binh nuoc mau xanh.",
    ),
    (
        "Lien he 079203004525 gap chi Tr\u1ea7n Th\u1ecb B\u00ecnh.",
        "Lien he 079******525 gap chi T**** T**** B****.",
    ),
    (
        "Gui email qua test.user@gmail.com, MSSV 18120345.",
        "Gui email qua t***r@gmail.com, MSSV 18****45.",
    ),
    (
        "nguyen van an",
        "n**** v**** a",
    ),
    (
        "tran thi binh",
        "t**** t**** b****",
    ),
    (
        "le minh khang",
        "l m**** k****",
    ),
    (
        "toi gap nguyen van an o san bong",
        "toi gap n**** v**** a o san bong",
    ),
    (
        "the cua tran thi binh roi o thu vien",
        "the cua t**** t**** b**** roi o thu vien",
    ),
]


@pytest.mark.parametrize("raw, expected", SANITIZE_TEXT_TESTS)
def test_sanitize_text(raw, expected):
    assert sanitize_text(raw) == expected


def test_build_public_preview():
    title, desc, location_public = build_public_preview(
        post_type="lost",
        category="wallet",
        description_private="M\u1ea5t vi cua Nguy\u1ec5n V\u0103n An gan Th\u01b0 Vi\u1ec7n. SDT: 0938123432",
        location_text="Th\u01b0 Vi\u1ec7n tang 1",
        locale="vi",
    )
    assert title == "[Th\u1ea5t l\u1ea1c] V\u00ed - Th\u01b0 Vi\u1ec7n tang 1"
    assert location_public == "Th\u01b0 Vi\u1ec7n tang 1"
    assert "N**** V**** A" in desc
    assert "093 *** **32" in desc
    assert "0938123432" not in desc
    assert "Nguy\u1ec5n V\u0103n An" not in desc

    title, desc, location_public = build_public_preview(
        post_type="found",
        category="phone",
        description_private="Found iPhone of John Doe. Contact: john_doe@yahoo.co.uk",
        location_text="Library 2nd floor",
        locale="en",
    )
    assert title == "[Found] Phone - Library 2nd floor"
    assert location_public == "Library 2nd floor"
    assert "J**** D****" in desc
    assert "j***e@yahoo.co.uk" in desc
    assert "john_doe@yahoo.co.uk" not in desc

    title, desc, location_public = build_public_preview(
        post_type="lost",
        category="key",
        description_private="Lost keys.",
        location_text=None,
        locale="vi",
    )
    assert title == "[Th\u1ea5t l\u1ea1c] Ch\u00eca kh\u00f3a"
    assert desc == "Lost keys."
    assert location_public is None

    title, _desc, location_public = build_public_preview(
        post_type="lost",
        category="other",
        description_private="Lost items.",
        location_text="Gan nha xe gap anh Nguy\u1ec5n V\u0103n An",
        locale="vi",
    )
    assert "N**** V**** A" in title
    assert "Nguy\u1ec5n V\u0103n An" not in title
    assert location_public is not None
    assert "Nguy\u1ec5n V\u0103n An" not in location_public

    title, desc, location_public = build_public_preview(
        post_type="lost",
        category="wallet",
        description_private="toi gap nguyen van an o san bong",
        location_text="the cua tran thi binh roi o thu vien",
        locale="vi",
    )
    assert "nguyen van an" not in desc
    assert "tran thi binh" not in title.lower()
    assert "tran thi binh" not in (location_public or "")
    assert "n**** v**** a" in desc
    assert "t**** t**** b****" in title.lower()


# ─────────────────────────────────────────────
# Phase 11D-D1: Runtime Drift Containment Tests
# ─────────────────────────────────────────────


def test_build_public_preview_is_deterministic_only_by_default():
    """D1: build_public_preview returns deterministic output even if
    local_ai_gateway.is_available() would return True. The AI rewrite/soft-PII
    branch has been removed from sanitizer.py."""
    title, desc, loc = build_public_preview(
        post_type="lost",
        category="wallet",
        description_private="Mất ví của Nguyễn Văn An gần Thư Viện. SDT: 0938123432",
        location_text="Thư Viện tầng 1",
        locale="vi",
    )
    # Deterministic title from type/category/location
    assert title == "[Thất lạc] Ví - Thư Viện tầng 1"
    # Deterministic sanitized description (no AI rewrite applied)
    assert "093 *** **32" in desc
    assert "0938123432" not in desc
    assert "N**** V**** A" in desc
    assert "Nguyễn Văn An" not in desc
    # Location is sanitized deterministically
    assert loc == "Thư Viện tầng 1"


def test_build_public_preview_with_raw_pii_handled_deterministically():
    """D1: Unsafe/raw-PII-like input is handled by deterministic sanitizer.
    No AI fallback is needed."""
    title, desc, loc = build_public_preview(
        post_type="lost",
        category="phone",
        description_private="Call 0938123432 or email test.user@gmail.com",
        location_text="Library",
        locale="en",
    )
    assert title == "[Lost] Phone - Library"
    assert "093 *** **32" in desc
    assert "0938123432" not in desc
    assert "t***r@gmail.com" in desc
    assert "test.user@gmail.com" not in desc


def test_build_public_preview_en_locale():
    """D1: English locale produces English deterministic title."""
    title, desc, loc = build_public_preview(
        post_type="found",
        category="student_card",
        description_private="Found student card near the library. No PII.",
        location_text="Library main hall",
        locale="en",
    )
    assert title == "[Found] Student card - Library main hall"
    assert desc == "Found student card near the library. No PII."
    assert loc == "Library main hall"


def test_build_public_preview_vi_locale():
    """D1: Vietnamese locale produces Vietnamese deterministic title."""
    title, desc, loc = build_public_preview(
        post_type="lost",
        category="key",
        description_private="Mất chìa khóa phòng học.",
        location_text="Phòng học",
        locale="vi",
    )
    assert title == "[Thất lạc] Chìa khóa - Phòng học"
    assert desc == "Mất chìa khóa phòng học."
    assert loc == "Phòng học"


def test_build_public_preview_no_location():
    """D1: Title without location works deterministically."""
    title, desc, loc = build_public_preview(
        post_type="lost",
        category="electronics",
        description_private="Lost a laptop.",
        location_text=None,
        locale="en",
    )
    assert title == "[Lost] Electronics"
    assert "Lost a laptop." in desc
    assert loc is None


def test_build_public_preview_category_other():
    """D1: 'other' category falls through deterministically."""
    title, desc, loc = build_public_preview(
        post_type="found",
        category="other",
        description_private="Found a backpack.",
        location_text="Near canteen",
        locale="en",
    )
    assert title == "[Found] Other - Near canteen"
