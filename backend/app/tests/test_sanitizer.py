from __future__ import annotations

import pytest
from app.services.sanitizer import (
    mask_phone,
    mask_student_id,
    mask_citizen_id,
    mask_email,
    mask_license_plate,
    mask_basic_full_name,
    sanitize_text,
    build_public_preview,
)

# 1. Exact required examples
REQUIRED_EXAMPLES = [
    ("0938123432", "093 *** **32"),
    ("079203004525", "079******525"),
    ("2251120345", "225****345"),
    ("nguyenvana@student.edu.vn", "n***a@student.edu.vn"),
    ("59A1-12345", "59A1-***45"),
    ("Nguyễn Văn An", "N**** V**** A"),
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

# 2. Phone masking edge cases (10 cases)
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

# 3. Student ID masking edge cases (8 cases)
STUDENT_ID_TESTS = [
    ("2251120345", "225****345"),
    ("225-112-0345", "225****345"),
    ("18120345", "18****45"),  # 8-digit student ID
    ("20261122", "20****22"),   # 8-digit
    ("52000888", "52****88"),   # 8-digit
    ("2011034526", "201****526"),
    ("1234567890", "123****890"),
    ("9999999999", "999****999"),
]

@pytest.mark.parametrize("raw, expected", STUDENT_ID_TESTS)
def test_mask_student_id(raw, expected):
    assert mask_student_id(raw) == expected

# 4. Citizen ID masking edge cases (8 cases)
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

# 5. Email masking edge cases (8 cases)
EMAIL_TESTS = [
    ("nguyenvana@student.edu.vn", "n***a@student.edu.vn"),
    ("test.user@gmail.com", "t***r@gmail.com"),
    ("abc@hcmut.edu.vn", "a***c@hcmut.edu.vn"),
    ("a@b.com", "*@b.com"),  # short local part
    ("me@domain.com", "m***e@domain.com"),
    ("john_doe@yahoo.co.uk", "j***e@yahoo.co.uk"),
    ("admin.lostfound@campus.vn", "a***d@campus.vn"),
    ("12345@student.hcmus.edu.vn", "1***5@student.hcmus.edu.vn"),
]

@pytest.mark.parametrize("raw, expected", EMAIL_TESTS)
def test_mask_email(raw, expected):
    assert mask_email(raw) == expected

# 6. License plate masking edge cases (8 cases)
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

# 7. Name masking edge cases (8 cases)
NAME_TESTS = [
    ("Nguyễn Văn An", "N**** V**** A"),
    ("Lê Thị Bình", "L T**** B****"),
    ("Trần Văn Cường", "T**** V**** C****"),
    ("Võ Văn Dũng", "V V**** D****"),
    ("Phan Huy", "P**** H****"),
    ("Lê An", "L A"),
    ("Hoàng Thị Minh Thư", "H**** T**** M**** T****"),
    ("Nguyễn Hoàng Nam Anh", "N**** H**** N**** A****"),
]

@pytest.mark.parametrize("raw, expected", NAME_TESTS)
def test_mask_basic_full_name(raw, expected):
    assert mask_basic_full_name(raw) == expected

# 8. Sanitize text with diacritics, multiple PIIs, and false-positive prevention (10 cases)
SANITIZE_TEXT_TESTS = [
    (
        "Tôi tên là Nguyễn Văn An, học lớp đại học. SĐT: 0938123432",
        "Tôi tên là N**** V**** A, học lớp đại học. SĐT: 093 *** **32"
    ),
    (
        "Nhặt được ví của bạn Nguyễn Văn An, MSSV: 2251120345",
        "Nhặt được ví của bạn N**** V**** A, MSSV: 225****345"
    ),
    (
        "Liên hệ qua email nguyenvana@student.edu.vn hoặc biển số xe 59A1-12345",
        "Liên hệ qua email n***a@student.edu.vn hoặc biển số xe 59A1-***45"
    ),
    (
        "Đây là văn bản bình thường không có PII gì cả.",
        "Đây là văn bản bình thường không có PII gì cả."
    ),
    (
        "Sinh Viên có thể lên Thư Viện lúc 8h sáng.",
        "Sinh Viên có thể lên Thư Viện lúc 8h sáng."  # Thư Viện and Sinh Viên should not be masked
    ),
    (
        "Tôi đi qua Hồ Bơi gặp anh Lê Thị Bình đi Xe Máy biển 59A1-12345.",
        "Tôi đi qua Hồ Bơi gặp anh L T**** B**** đi Xe Máy biển 59A1-***45."  # Hồ Bơi, Xe Máy ignored, Lê Thị Bình, license plate masked
    ),
    (
        "Mất thẻ sinh viên tại Cổng Trường gần Căng Tin.",
        "Mất thẻ sinh viên tại Cổng Trường gần Căng Tin."
    ),
    (
        "Có chiếc xe đạp hiệu Martin và bình nước màu xanh.",
        "Có chiếc xe đạp hiệu Martin và bình nước màu xanh."
    ),
    (
        "Liên hệ 079203004525 gặp chị Trần Thị Bình.",
        "Liên hệ 079******525 gặp chị T**** T**** B****."
    ),
    (
        "Gửi email qua test.user@gmail.com, MSSV 18120345.",
        "Gửi email qua t***r@gmail.com, MSSV 18****45."
    )
]

@pytest.mark.parametrize("raw, expected", SANITIZE_TEXT_TESTS)
def test_sanitize_text(raw, expected):
    assert sanitize_text(raw) == expected

# 9. Test build_public_preview (4 cases)
def test_build_public_preview():
    # Test case 1: VI, lost
    title, desc = build_public_preview(
        post_type="lost",
        category="wallet",
        description_private="Mất ví của Nguyễn Văn An gần Thư Viện. SĐT: 0938123432",
        location_text="Thư Viện tầng 1",
        locale="vi"
    )
    assert title == "[Thất lạc] Ví - Thư Viện tầng 1"
    assert "N**** V**** A" in desc
    assert "093 *** **32" in desc
    assert "0938123432" not in desc
    assert "Nguyễn Văn An" not in desc

    # Test case 2: EN, found
    title, desc = build_public_preview(
        post_type="found",
        category="phone",
        description_private="Found iPhone of John Doe. Contact: john_doe@yahoo.co.uk",
        location_text="Library 2nd floor",
        locale="en"
    )
    assert title == "[Found] Phone - Library 2nd floor"
    assert "J**** D****" in desc
    assert "j***e@yahoo.co.uk" in desc
    assert "john_doe@yahoo.co.uk" not in desc

    # Test case 3: Empty location
    title, desc = build_public_preview(
        post_type="lost",
        category="key",
        description_private="Lost keys.",
        location_text=None,
        locale="vi"
    )
    assert title == "[Thất lạc] Chìa khóa"
    assert desc == "Lost keys."

    # Test case 4: Sanitized location
    title, desc = build_public_preview(
        post_type="lost",
        category="other",
        description_private="Lost items.",
        location_text="Gần nhà xe gặp anh Nguyễn Văn An",
        locale="vi"
    )
    assert "N**** V**** A" in title
    assert "Nguyễn Văn An" not in title
