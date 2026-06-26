import re

# Set of common non-name capitalized phrases to ignore to minimize false positives
IGNORE_PHRASES = {
    "thư viện", "thu vien", "điện thoại", "dien thoai",
    "sinh viên", "sinh vien", "trường đại học", "truong dai hoc",
    "đại học", "dai hoc", "hành lang", "hanh lang",
    "phòng học", "phong hoc", "nhà xe", "nha xe",
    "tòa nhà", "toa nha", "cổng trường", "cong truong",
    "căng tin", "cang tin", "sân bóng", "san bong",
    "hồ bơi", "ho boi", "giấy tờ", "giay to",
    "thẻ sinh viên", "the sinh vien", "xe máy", "xe may",
    "xe đạp", "xe dap", "bình nước", "binh nuoc",
    "chìa khóa", "chia khoa", "tai nghe", "laptop", "chuột",
    "bàn phím", "siêu thị", "căn tin", "báo cáo", "bao cao"
}

LOWERCASE_NAME_LETTERS = (
    "a-zàáâãèéêìíòóôõùúăđĩũơưạảấầẩẫậ"
    "ắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộ"
    "ớờởỡợụủứừửữựỳýỷỹ"
)
LOWERCASE_VIETNAMESE_SURNAMES = (
    "nguyen", "nguyễn", "tran", "trần", "le", "lê", "pham", "phạm",
    "phan", "huynh", "huỳnh", "hoang", "hoàng", "vu", "vũ", "vo", "võ",
    "dang", "đặng", "bui", "bùi", "do", "đỗ", "ho", "hồ", "ngo", "ngô",
    "duong", "dương", "ly", "lý"
)
LOWERCASE_VIETNAMESE_MIDDLE_TOKENS = (
    "van", "văn", "thi", "thị", "ngoc", "ngọc", "minh", "duc", "đức",
    "hoang", "hoàng", "quoc", "quốc", "thanh", "huu", "hữu", "xuan", "xuân",
    "kim", "anh", "gia", "nhat", "nhật", "tuan", "tuấn", "khanh", "thu",
    "thư", "phuong", "phương", "hong", "hồng", "my", "mỹ", "hai", "nam"
)


def _build_choice_pattern(values: tuple[str, ...]) -> str:
    return "|".join(sorted((re.escape(value) for value in values), key=len, reverse=True))


LOWERCASE_SURNAME_PATTERN = _build_choice_pattern(LOWERCASE_VIETNAMESE_SURNAMES)
LOWERCASE_MIDDLE_PATTERN = _build_choice_pattern(LOWERCASE_VIETNAMESE_MIDDLE_TOKENS)
LOWERCASE_FULL_NAME_PATTERN = re.compile(
    rf"(?<![\w*])(?:{LOWERCASE_SURNAME_PATTERN})(?:\s+(?:{LOWERCASE_MIDDLE_PATTERN})){{0,2}}\s+[{LOWERCASE_NAME_LETTERS}]+(?![\w*])"
)

def mask_phone(text: str) -> str:
    """Mask Vietnamese phone numbers (e.g. 0938123432 -> 093 *** **32)"""
    def repl(match):
        val = match.group(0)
        digits = re.sub(r'\D', '', val)
        # Handle +84 / 84 prefix normalization for length checking
        is_plus = val.startswith('+')
        if digits.startswith('84'):
            digits = '0' + digits[2:]
        if len(digits) == 10:
            return f"{digits[:3]} *** **{digits[8:]}"
        return val
    # Matches sequences of 10 digits starting with 0 or +84/84 equivalent, with optional separators
    return re.sub(r'(?:\+84|84|0)[35789](?:[-.\s]?\d){8}\b', repl, text)

def mask_student_id(text: str) -> str:
    """Mask student IDs (e.g. 2251120345 -> 225****345)"""
    def repl(match):
        val = match.group(0)
        digits = re.sub(r'\D', '', val)
        if len(digits) == 10:
            return f"{digits[:3]}****{digits[7:]}"
        elif len(digits) == 8:
            return f"{digits[:2]}****{digits[6:]}"
        return val
    # Matches 8 or 10 digit numbers starting with 1-9 (to avoid overlap with phone numbers starting with 0)
    return re.sub(r'\b[1-9](?:[-.\s]?\d){7}\b|\b[1-9](?:[-.\s]?\d){9}\b', repl, text)

def mask_citizen_id(text: str) -> str:
    """Mask citizen IDs (e.g. 079203004525 -> 079******525)"""
    def repl(match):
        val = match.group(0)
        digits = re.sub(r'\D', '', val)
        if len(digits) == 12:
            return f"{digits[:3]}******{digits[9:]}"
        return val
    return re.sub(r'\b\d(?:[-.\s]?\d){11}\b', repl, text)

def mask_email(text: str) -> str:
    """Mask email addresses (e.g. nguyenvana@student.edu.vn -> n***a@student.edu.vn)"""
    pattern = r'\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b'
    def repl(match):
        local_part = match.group(1)
        domain = match.group(2)
        if len(local_part) >= 2:
            return f"{local_part[0]}***{local_part[-1]}@{domain}"
        return f"*@{domain}"
    return re.sub(pattern, repl, text)

def mask_license_plate(text: str) -> str:
    """Mask license plates (e.g. 59A1-12345 -> 59A1-***45)"""
    pattern = r'\b(\d{2}[-.\s]?[A-Z][A-Z0-9]?[-.\s]?)(\d{2,3})([-.\s]?)(\d{2})\b'
    def repl(match):
        g1 = match.group(1)
        g2 = match.group(2)
        g3 = match.group(3)
        g4 = match.group(4)
        mask = '*' * len(g2)
        return f"{g1}{mask}{g3}{g4}"
    return re.sub(pattern, repl, text)

def mask_basic_full_name(text: str) -> str:
    """Mask simple Vietnamese full names (e.g. Nguyễn Văn An -> N**** V**** A)"""
    words = text.split()
    masked_words = []
    for word in words:
        if len(word) > 2:
            # Word has diacritics / letters, mask keeping first letter and appending 4 asterisks
            masked_words.append(word[0] + "****")
        elif len(word) > 0:
            # Short word like "An" or "Lê", keep first letter only
            masked_words.append(word[0])
    return " ".join(masked_words)

def sanitize_text(text: str | None) -> str | None:
    """Applies all masking rules to a generic text, ensuring correct ordering to prevent overlaps."""
    if not text:
        return text

    # 1. Mask Citizen IDs (12 digits) first as it can overlap with phone numbers
    text = mask_citizen_id(text)

    # 2. Mask Student IDs (8-10 digits starting with 1-9)
    text = mask_student_id(text)

    # 3. Mask Phone Numbers (10 digits starting with 0)
    text = mask_phone(text)

    # 4. Mask Emails
    text = mask_email(text)

    # 5. Mask License Plates
    text = mask_license_plate(text)

    # 6. Mask Names (sequence of capitalized words)
    # Match capitalized Vietnamese letters sequence of 2 to 5 words
    name_pattern = r'\b[A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚĂĐĨŨƠƯĂẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲÝỶỸ][a-zàáâãèéêìíòóôõùúăđĩũơưăạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳýỷỹ]*(?:\s+[A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚĂĐĨŨƠƯĂẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲÝỶỸ][a-zàáâãèéêìíòóôõùúăđĩũơưăạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳýỷỹ]*){1,4}\b'

    def name_repl(match):
        val = match.group(0)
        # Normalize whitespace and lowercase to check against IGNORE_PHRASES
        normalized = " ".join(val.split()).lower()
        if normalized in IGNORE_PHRASES:
            return val
        return mask_basic_full_name(val)

    text = re.sub(name_pattern, name_repl, text)
    text = LOWERCASE_FULL_NAME_PATTERN.sub(name_repl, text)

    return text


def contains_raw_pii(text: str | None) -> bool:
    """Checks if the text contains any unmasked PII (phone, student_id, citizen_id, email, license_plate)."""
    if not text:
        return False
    # Check Phone Number
    if re.search(r'(?:\+84|84|0)[35789](?:[-.\s]?\d){8}\b', text):
        return True
    # Check Student ID
    if re.search(r'\b[1-9](?:[-.\s]?\d){7}\b|\b[1-9](?:[-.\s]?\d){9}\b', text):
        return True
    # Check Citizen ID
    if re.search(r'\b\d(?:[-.\s]?\d){11}\b', text):
        return True
    # Check Email
    for match in re.finditer(r'\b([A-Za-z0-9._%+\-*]+)@([A-Za-z0-9.\-*]+\.[A-Za-z]{2,})\b', text):
        local_part = match.group(1)
        if "*" not in local_part:
            return True
    # Check License Plate
    if re.search(r'\b(\d{2}[-.\s]?[A-Z][A-Z0-9]?[-.\s]?)(\d{2,3})([-.\s]?)(\d{2})\b', text):
        return True
    return False


def build_public_preview(
    post_type: str,
    category: str,
    description_private: str | None,
    location_text: str | None,
    locale: str = "vi",
) -> tuple[str, str | None, str | None]:
    """Generates the public title, description, and location for preview/publishing."""
    # Translate type and category for title
    if locale == "vi":
        type_lbl = "Thất lạc" if post_type == "lost" else "Nhặt được"
        cat_map = {
            "student_card": "Thẻ sinh viên",
            "wallet": "Ví",
            "phone": "Điện thoại",
            "key": "Chìa khóa",
            "electronics": "Thiết bị điện tử",
            "vehicle_related": "Phương tiện",
            "other": "Khác"
        }
    else:
        type_lbl = "Lost" if post_type == "lost" else "Found"
        cat_map = {
            "student_card": "Student card",
            "wallet": "Wallet",
            "phone": "Phone",
            "key": "Key",
            "electronics": "Electronics",
            "vehicle_related": "Vehicle related",
            "other": "Other"
        }

    cat_lbl = cat_map.get(category, category.replace("_", " ").title())

    # Sanitize description
    sanitized_desc = sanitize_text(description_private)

    # Sanitize location
    sanitized_loc = sanitize_text(location_text)

    # Optional AI Rewrite flow
    try:
        from app.services.local_ai import local_ai_gateway
        if local_ai_gateway.is_available() and sanitized_desc:
            ai_rewritten = local_ai_gateway.rewrite_public_post(
                input_text=sanitized_desc,
                locale=locale,
                category=category,
            )
            if ai_rewritten:
                # 1. Regex post-check
                if not contains_raw_pii(ai_rewritten):
                    # 2. Soft PII check
                    soft_pii_res = local_ai_gateway.detect_soft_pii(ai_rewritten, locale)
                    if soft_pii_res and not soft_pii_res.get("contains_pii", False):
                        sanitized_desc = ai_rewritten
    except Exception as e:
        # Gracefully handle any unexpected errors by falling back to the deterministic sanitized text
        import logging
        logging.getLogger(__name__).error(f"Error during AI sanitization: {e}")

    # Build title
    if sanitized_loc:
        title = f"[{type_lbl}] {cat_lbl} - {sanitized_loc}"
    else:
        title = f"[{type_lbl}] {cat_lbl}"

    return title, sanitized_desc, sanitized_loc
