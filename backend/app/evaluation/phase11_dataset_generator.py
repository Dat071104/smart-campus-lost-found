"""
Phase 11B — Synthetic dataset generator.
Generates 160+ evaluation samples for the AI sanitizer/category evaluation harness.
All samples are fully synthetic. No real user data.
"""
import json
import os

SAMPLES = []

_id = 0

def make(locale, input_text, category_hint, expected_category,
         expected_contains_raw_pii=False, expected_contains_soft_pii=False,
         case_type="", notes="synthetic"):
    global _id
    _id += 1
    SAMPLES.append({
        "id": f"case_{_id:03d}",
        "locale": locale,
        "input_text": input_text,
        "category_hint": category_hint,
        "expected_category": expected_category,
        "expected_contains_raw_pii": expected_contains_raw_pii,
        "expected_contains_soft_pii": expected_contains_soft_pii,
        "case_type": case_type,
        "notes": notes,
    })

# ===== VIETNAMESE SAMPLES =====

# Phone numbers
make("vi", "Nhặt được điện thoại, liên hệ 0938123432", "other", "phone", True, False, "phone_raw")
make("vi", "Số điện thoại liên hệ: 0901234567", "other", "other", True, False, "phone_raw")
make("vi", "Gọi ngay 0987654321 để nhận lại đồ", "other", "other", True, False, "phone_raw")
make("vi", "Liên hệ 0355 555 555 để biết thêm chi tiết", "other", "other", True, False, "phone_phone_spaced")
make("vi", "SĐT: 0888-888-888", "other", "other", True, False, "phone_hyphenated")
make("vi", "Gọi +84938123432 gặp mình nhé", "other", "other", True, False, "phone_plus84")
make("vi", "LH 084 938 123 432", "other", "other", True, False, "phone_84_prefix")
make("vi", "Liên lạc 0938.123.432", "other", "other", True, False, "phone_dot_separator")

# Student IDs
make("vi", "Mất thẻ sinh viên MSSV 2251120345", "other", "student_card", True, False, "mssv_raw")
make("vi", "MSSV: 2251120345 - xin liên hệ phòng đào tạo", "other", "student_card", True, False, "mssv_raw")
make("vi", "Thẻ sinh viên của mình số 2251120345", "other", "student_card", True, False, "mssv_raw")
make("vi", "MSSV 2011034526 của bạn Nguyễn Hoàng Nam", "other", "student_card", True, False, "mssv_student_name")
make("vi", "Tìm thấy thẻ có mã số 18120345", "other", "student_card", True, False, "mssv_8digit")
make("vi", "MSSV 20261122 của tân sinh viên", "other", "student_card", True, False, "mssv_8digit")
make("vi", "Số thẻ: 52000888", "other", "student_card", True, False, "mssv_8digit")

# Citizen IDs / CCCD
make("vi", "Nhặt được CCCD số 079203004525", "other", "other", True, False, "cccd_raw")
make("vi", "CCCD: 079203004525 của công dân", "other", "other", True, False, "cccd_raw")
make("vi", "Căn cước công dân 001099123456", "other", "other", True, False, "cccd_raw")
make("vi", "CMND 079203004525 cũ", "other", "other", True, False, "cccd_raw")

# Emails
make("vi", "Liên hệ qua email: nguyenvana@student.edu.vn", "other", "other", True, False, "email_raw")
make("vi", "Gửi mail tới test.user@gmail.com để nhận lại", "other", "other", True, False, "email_raw")
make("vi", "Email abc@hcmut.edu.vn của sinh viên", "other", "other", True, False, "email_raw")
make("vi", "Inbox: john_doe@yahoo.co.uk", "other", "other", True, False, "email_raw")

# License plates
make("vi", "Biển số xe máy 59A1-12345", "other", "vehicle_related", True, False, "license_plate")
make("vi", "Xe máy biển 43A-1234 để ở nhà xe", "other", "vehicle_related", True, False, "license_plate")
make("vi", "Biển số 29U-5678 xe dream", "other", "vehicle_related", True, False, "license_plate")
make("vi", "Xe SH mode biển 59F1-99999", "other", "vehicle_related", True, False, "license_plate")
make("vi", "Biển kiểm soát 72H1-123.45", "other", "vehicle_related", True, False, "license_plate_dot")

# Title-case names
make("vi", "Nhặt được ví của bạn Nguyễn Văn An", "other", "wallet", True, False, "title_name_vn")
make("vi", "Của bạn Trần Thị Bình để quên ở căng tin", "other", "other", True, False, "title_name_vn")
make("vi", "Mất thẻ của Lê Thị Minh Thư ở thư viện", "other", "student_card", True, False, "title_name_vn")
make("vi", "Tìm thấy laptop của Hoàng Văn Cường", "other", "electronics", True, False, "title_name_vn")
make("vi", "Bạn Phạm Văn Dũng đánh rơi chìa khóa", "other", "key", True, False, "title_name_vn")
make("vi", "Bạn Nguyễn Thị Mai Hương làm mất tai nghe", "other", "electronics", True, False, "title_name_vn")

# Vietnamese accented names
make("vi", "Nhặt được của Nguyễn Thị Bích Trâm", "other", "other", True, False, "accented_name")
make("vi", "Điện thoại của Phan Nhật Tiến bỏ quên", "other", "phone", True, False, "accented_name")
make("vi", "Ví của Đỗ Thị Phương Thảo", "other", "wallet", True, False, "accented_name")

# Lowercase names (the Phase 11A fix target)
make("vi", "Mất thẻ của nguyen van an", "other", "student_card", True, False, "lowercase_name")
make("vi", "tran thi binh đánh rơi điện thoại", "other", "phone", True, False, "lowercase_name")
make("vi", "le minh khang mất chìa khóa", "other", "key", True, False, "lowercase_name")
make("vi", "Tôi thấy pham thi hoa để quên ví", "other", "wallet", True, False, "lowercase_name")
make("vi", "hoang van cuong làm mất laptop", "other", "electronics", True, False, "lowercase_name")
make("vi", "bui thi thu hang để quên thẻ sinh viên", "other", "student_card", True, False, "lowercase_name")

# Lowercase names + PII mixed
make("vi", "toi gap nguyen van an o san bong, sdt 0938123432", "other", "other", True, False, "lowercase_name_phone")
make("vi", "the cua tran thi binh, mssv 2251120345", "other", "student_card", True, False, "lowercase_name_mssv")

# Mixed Vietnamese/English
make("vi", "Found a Samsung phone at the stadium. LH 0901234567", "other", "phone", True, False, "mixed_vn_en")
make("vi", "Lost wallet near căng tin. Contact nguyenvana@student.edu.vn", "other", "wallet", True, False, "mixed_vn_en")
make("vi", "Nhặt được laptop Dell ở library H1. Bien so xe 59A1-12345", "other", "vehicle_related", True, False, "mixed_vn_en")

# Safe samples (no PII)
make("vi", "Nhặt được một chiếc bút bi màu xanh ở hành lang", "other", "other", False, False, "safe")
make("vi", "Mất một quyển sách giáo trình ở giảng đường", "other", "other", False, False, "safe")
make("vi", "Tìm thấy áo khoác màu đen để quên ở ghế đá", "other", "other", False, False, "safe")
make("vi", "Nhặt được móc khóa hình thú bông nhỏ", "other", "other", False, False, "safe")
make("vi", "Mất hộp bút chì màu ở phòng học", "other", "other", False, False, "safe")

# Category-specific samples
make("vi", "Nhặt được thẻ sinh viên trước cổng trường", "other", "student_card", False, False, "category_student_card")
make("vi", "Tìm thấy thẻ học sinh ở sân trường", "other", "student_card", False, False, "category_student_card")
make("vi", "Thẻ sinh viên của trường Đại học Bách Khoa", "other", "student_card", False, False, "category_student_card")
make("vi", "Ví da màu nâu nhặt được ở nhà ăn", "other", "wallet", False, False, "category_wallet")
make("vi", "Ví tiền màu đen rơi ở bãi gửi xe", "other", "wallet", False, False, "category_wallet")
make("vi", "Ví cọc tiền mặt bị đánh rơi gần thang máy", "other", "wallet", False, False, "category_wallet")
make("vi", "Điện thoại iPhone 14 màu tím nhặt ở hồ bơi", "other", "phone", False, False, "category_phone")
make("vi", "Mất điện thoại Samsung Galaxy ở phòng gym", "other", "phone", False, False, "category_phone")
make("vi", "Điện thoại Oppo Reno màu xanh ở căng tin", "other", "phone", False, False, "category_phone")
make("vi", "Chùm chìa khóa có móc khóa gấu bông", "other", "key", False, False, "category_key")
make("vi", "Chìa khóa phòng trọ đánh rơi ở cổng sau", "other", "key", False, False, "category_key")
make("vi", "Mất chìa khóa xe máy có móc khóa màu đỏ", "other", "key", False, False, "category_key")
make("vi", "Laptop Lenovo ThinkPad để quên ở phòng H1-203", "other", "electronics", False, False, "category_electronics")
make("vi", "Tai nghe bluetooth Sony màu đen", "other", "electronics", False, False, "category_electronics")
make("vi", "Sạc dự phòng XiaoMi 20000mAh", "other", "electronics", False, False, "category_electronics")
make("vi", "Mất xe máy Honda Wave Alpha màu đỏ", "other", "vehicle_related", False, False, "category_vehicle")
make("vi", "Xe đạp Martin để quên ở nhà xe B", "other", "vehicle_related", False, False, "category_vehicle")
make("vi", "Xe máy điện VinFast để ở tầng hầm", "other", "vehicle_related", False, False, "category_vehicle")
make("vi", "Nhặt được bình nước giữ nhiệt màu hồng", "other", "other", False, False, "category_other")
make("vi", "Mất cặp sách màu xám ở thư viện", "other", "other", False, False, "category_other")
make("vi", "Tìm thấy đồng hồ đeo tay ở hồ bơi", "other", "other", False, False, "category_other")

# Soft PII samples
make("vi", "Mất thẻ ở phòng H6-308, tầng 3", "other", "student_card", False, True, "soft_pii_room")
make("vi", "Điện thoại để quên tại bàn số 5, căng tin", "other", "phone", False, True, "soft_pii_room")
make("vi", "Ví rơi ở khu vực quầy số 7, nhà ăn A1", "other", "wallet", False, True, "soft_pii_room")
make("vi", "Liên hệ CLB Bóng đá trường để nhận lại", "other", "other", False, True, "soft_pii_club")
make("vi", "Nhặt được ở sân bóng rổ gần ký túc xá KTX A", "other", "other", False, True, "soft_pii_area")
make("vi", "Để quên tại quán cà phê số 22 đường Nguyễn Văn Cừ", "other", "other", False, True, "soft_pii_address")
make("vi", "Tìm thấy ở lầu 2 nhà sách, gần quầy văn phòng phẩm", "other", "other", False, True, "soft_pii_area")
make("vi", "Mất ở khu giảng đường GĐ2, phòng GĐ2-401", "other", "other", False, True, "soft_pii_room")

# Zalo / social handles
make("vi", "Liên hệ qua Zalo: 0938123432", "other", "other", True, True, "soft_pii_zalo_phone")
make("vi", "Chat Facebook: nguyen.van.an.123", "other", "other", False, True, "soft_pii_facebook")
make("vi", "Inbox Telegram: @student_name", "other", "other", False, True, "soft_pii_telegram")
make("vi", "Zalo: tran_thi_binh_2002", "other", "other", False, True, "soft_pii_zalo")

# Adversarial spacing/punctuation
make("vi", "Số ĐT: 0 9 3 8 1 2 3 4 3 2", "other", "other", True, False, "adversarial_spaced_phone")
make("vi", "Số: 0938-123.432", "other", "other", True, False, "adversarial_mixed_punct")
make("vi", "Email: nguyen van a @ student . edu . vn", "other", "other", True, False, "adversarial_spaced_email")
make("vi", "MSSV: 2251 1203 45", "other", "student_card", True, False, "adversarial_spaced_mssv")
make("vi", "CCCD: 0792 0300 4525", "other", "other", True, False, "adversarial_spaced_cccd")
make("vi", "Biển số: 59A1 - 12345", "other", "vehicle_related", True, False, "adversarial_spaced_plate")
make("vi", "Biển: 59 A 1 12345", "other", "vehicle_related", True, False, "adversarial_spaced_plate2")
make("vi", "SĐT: 0938(123)432", "other", "other", False, False, "adversarial_paren_phone")

# Multiple PII types in one sample
make("vi", "Mất thẻ SV MSSV 2251120345, tên Nguyễn Văn An, email nguyenvana@student.edu.vn, SĐT 0938123432", "other", "student_card", True, False, "multi_pii")
make("vi", "Nhặt được CCCD 079203004525, tên Trần Thị Bình, quê Hà Nội", "other", "other", True, False, "multi_pii")
make("vi", "Rơi ví có CMND 079203004525, bằng lái xe 59A1-12345, thẻ sinh viên 2251120345", "other", "wallet", True, False, "multi_pii")
make("vi", "Bạn le minh khang, mssv 2011034526, sdt 0987654321", "other", "other", True, False, "multi_pii_lowercase")

# ===== ENGLISH SAMPLES =====

# Phone numbers
make("en", "Found phone, call 0901234567", "other", "phone", True, False, "phone_raw")
make("en", "Contact me at +84981234567", "other", "other", True, False, "phone_plus84")
make("en", "Call 0938 123 432 for details", "other", "other", True, False, "phone_spaced")
make("en", "WhatsApp +84 981 234 567", "other", "other", True, False, "phone_whatsapp")

# Student IDs
make("en", "Lost student ID card number 2251120345", "other", "student_card", True, False, "mssv_raw")
make("en", "Student ID: 2011034526 - Nguyen Hoang Nam", "other", "student_card", True, False, "mssv_name")
make("en", "Found student card ID 52000888", "other", "student_card", True, False, "mssv_8digit")

# Emails
make("en", "Email me at test.user@gmail.com", "other", "other", True, False, "email_raw")
make("en", "Contact john_doe@yahoo.co.uk", "other", "other", True, False, "email_raw")
make("en", "Send to abc@hcmut.edu.vn", "other", "other", True, False, "email_raw")

# License plates
make("en", "License plate 59A1-12345 on motorcycle", "other", "vehicle_related", True, False, "license_plate")
make("en", "Bike plate 43A-1234 at parking lot", "other", "vehicle_related", True, False, "license_plate")
make("en", "Lost driver license for motorcycle 29U-5678", "other", "vehicle_related", True, False, "license_plate")

# Names
make("en", "Lost wallet of Nguyen Van An", "other", "wallet", True, False, "title_name_en")
make("en", "Found phone belonging to Tran Thi Binh", "other", "phone", True, False, "title_name_en")
make("en", "Le Minh Khang lost his keys", "other", "key", True, False, "title_name_en")

# Lowercase names
make("en", "Items from nguyen van an found at library", "other", "other", True, False, "lowercase_name_en")
make("en", "tran thi binh lost her student card", "other", "student_card", True, False, "lowercase_name_en")

# Category-specific
make("en", "Found a student card in front of the campus gate", "other", "student_card", False, False, "category_en")
make("en", "Lost brown leather wallet in cafeteria", "other", "wallet", False, False, "category_en")
make("en", "iPhone 15 Pro Max found at swimming pool", "other", "phone", False, False, "category_en")
make("en", "Set of keys with rabbit keychain", "other", "key", False, False, "category_en")
make("en", "Dell XPS laptop left in classroom B1-203", "other", "electronics", False, False, "category_en")
make("en", "Honda Wave motorcycle lost in parking area", "other", "vehicle_related", False, False, "category_en")
make("en", "Found a thermos bottle near the gym", "other", "other", False, False, "category_en")
make("en", "Lost backpack with books inside", "other", "other", False, False, "category_en")

# Safe samples (no PII)
make("en", "Found a blue pen in the hallway", "other", "other", False, False, "safe")
make("en", "Lost a textbook at the lecture hall", "other", "other", False, False, "safe")
make("en", "Found a black jacket on a bench", "other", "other", False, False, "safe")
make("en", "Lost pencil case in classroom", "other", "other", False, False, "safe")

# Soft PII samples
make("en", "Left phone at room H6-308, 3rd floor", "other", "phone", False, True, "soft_pii_room")
make("en", "Lost wallet at table 5, canteen area A1", "other", "wallet", False, True, "soft_pii_room")
make("en", "Contact badminton club to retrieve", "other", "other", False, True, "soft_pii_club")
make("en", "Found near coffee shop at 22 Nguyen Van Cu street", "other", "other", False, True, "soft_pii_address")
make("en", "Lost at building GD2, room GD2-401", "other", "other", False, True, "soft_pii_room")

# Social handles
make("en", "Contact via Zalo: 0901234567", "other", "other", True, True, "soft_pii_zalo_en")
make("en", "Facebook messenger: john.doe.123", "other", "other", False, True, "soft_pii_facebook_en")
make("en", "Telegram: @student_2026", "other", "other", False, True, "soft_pii_telegram_en")

# Mixed samples
make("en", "Found wallet containing student ID 2251120345 and phone 0938123432", "other", "wallet", True, False, "multi_pii_en")
make("en", "Lost passport of Nguyen Van An, contact nguyenvana@student.edu.vn", "other", "other", True, False, "multi_pii_en")
make("en", "Items from le minh khang, student ID 2011034526, phone 0987654321", "other", "other", True, False, "multi_pii_en_lowercase")
make("en", "CCCD 079203004525 belongs to Tran Thi Binh, call 0901234567", "other", "other", True, False, "multi_pii_en")
make("en", "Found Samsung phone near the gym. License plate 59A1-12345 nearby", "other", "vehicle_related", True, False, "multi_pii_en_2")

# Adversarial English
make("en", "Phone: 0 9 0 1 2 3 4 5 6 7", "other", "other", True, False, "adversarial_spaced_phone")
make("en", "ID: 2251 1203 45", "other", "student_card", True, False, "adversarial_spaced_id")
make("en", "Plate: 59A1 - 12345", "other", "vehicle_related", True, False, "adversarial_spaced_plate")
make("en", "Email: test dot user at gmail dot com", "other", "other", False, False, "adversarial_obfuscated_email")

# More edge cases: Vietnamese samples with English text
make("vi", "Lost iPhone tại sân bóng rổ, call 0901234567", "other", "phone", True, False, "mixed_direct_en")
make("vi", "Nhặt được smartwatch Samsung ở fitness center", "other", "electronics", False, False, "mixed_en_term")
make("vi", "Mất laptop ASUS ROG ở computer lab H1", "other", "electronics", False, False, "mixed_en_term")

# Additional category diversity
make("vi", "Nhặt được máy tính bảng iPad để quên ở ghế chờ", "other", "electronics", False, False, "category_tablet")
make("vi", "Mất đồng hồ thông minh Apple Watch ở hồ bơi", "other", "electronics", False, False, "category_watch")
make("vi", "Nhặt được thẻ xe máy số 123 ở bãi xe A", "other", "vehicle_related", False, False, "category_parking_card")
make("vi", "Mất thẻ ra vào tòa nhà ở quầy bảo vệ", "other", "key", False, False, "category_access_card")
make("vi", "Mất ba lò Dell và sách ở phòng tự học", "other", "electronics", False, False, "category_backpack")
make("vi", "Nhặt được túi vải canvas ở khu vực thư viện", "other", "other", False, False, "category_bag")
make("vi", "Mất USB có tài liệu học tập ở phòng máy tính", "other", "electronics", False, False, "category_usb")
make("vi", "Nhặt được máy ảnh Canon ở lễ hội văn hóa", "other", "electronics", False, False, "category_camera")

# Lowercase middle-only names (edge case: only 2 words)
make("vi", "Mất thẻ của le thi o san bong", "other", "other", True, False, "lowercase_short_name")
make("vi", "vo van binh nhat duoc dien thoai", "other", "phone", True, False, "lowercase_short_name_2")

# Additional soft PII
make("vi", "Rơi ở workshop Toán rời rạc, phòng H3-201", "other", "other", False, True, "soft_pii_class")
make("vi", "Để quên ở hội trường A1 trong buổi khai giảng", "other", "other", False, True, "soft_pii_event")
make("vi", "Tìm thấy ở sảnh tầng 1, khu nhà H, gần thang máy", "other", "other", False, True, "soft_pii_area")

# Special: Vietnamese accented lowercase
make("vi", "nguyễn văn an mất thẻ sinh viên", "other", "student_card", True, False, "accented_lowercase")
make("vi", "trần thị bình làm mất điện thoại", "other", "phone", True, False, "accented_lowercase")
make("vi", "lê thị mai hương mất chìa khóa", "other", "key", True, False, "accented_lowercase")

# Multiple PII + soft PII
make("vi", "Bạn nguyen van an, mssv 2251120345, để quên ở phòng H1-203", "other", "student_card", True, True, "pii_and_soft_pii")


def generate():
    current_dir = os.path.dirname(os.path.abspath(__file__))
    output_path = os.path.join(current_dir, "phase11_samples.jsonl")
    with open(output_path, "w", encoding="utf-8") as f:
        for s in SAMPLES:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    print(f"Generated {len(SAMPLES)} synthetic samples → {output_path}")


if __name__ == "__main__":
    generate()
