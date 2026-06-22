# Privacy Masking Policy

## Policy objective

Bao dam moi du lieu cong khai trong Campus Lost & Found duoc mask xac dinh, co the audit, va khong phu thuoc AI.

## Source of truth

Rule-based masking o backend la source of truth duy nhat cho noi dung cong khai. Local AI, neu bat, chi duoc rewrite sau khi da pre-mask va van phai qua post-check bang regex.

## Data classification

### Private fields

- `description_private`
- `raw_form_json_private`
- thong tin dinh danh day du
- anh tai lieu nhay cam
- thong tin lien he raw

### Public fields

- `title_public`
- `description_public`
- metadata can thiet da duoc sanitize
- category, post type, time range, normalized location an toan

## Mandatory masking targets

- Phone number
- MSSV / student ID
- CCCD / government ID
- Email
- License plate
- Basic full name tren giay to

## Required examples

| Raw | Public-safe |
| --- | --- |
| `0938123432` | `093 *** **32` |
| `079203004525` | `079******525` |
| `2251120345` | `225****345` |
| `nguyenvana@student.edu.vn` | `n***a@student.edu.vn` |
| `59A1-12345` | `59A1-***45` |
| `Nguyễn Văn An` | `N**** V**** A` |

## Publish flow

1. User gui draft voi public draft context + private identifying info.
2. Backend luu private fields tach biet.
3. Backend chay rule-based sanitizer.
4. Backend tao `title_public` va `description_public`.
5. User xem preview.
6. Chi khi user confirm thi post moi chuyen sang `active`.

## API rules

- Public feed/detail/search APIs khong duoc tra private fields.
- Notification payload khong duoc chua raw PII.
- Audit logs ghi event va field class, khong ghi raw sensitive values.
- Debug logs phai tranh in payload private.

## Image privacy rules

- Anh tai lieu nhay cam khong cong khai mac dinh.
- Chat image chi participant moi xem duoc.
- Strip EXIF/metadata neu kha thi o MVP.
- Anh khong thay the quy trinh masking text.

## AI interaction rules

- `USE_LOCAL_AI=false` van phai hoat dong binh thuong.
- AI output khong duoc bypass post-check.
- Neu AI timeout/unsafe, fallback sang rule-based output.
- AI khong duoc quyet dinh publish hoac xac dinh match.

## Verification requirement

- It nhat 50 test cases masking o Phase 4.
- Privacy tests phai xac minh public APIs khong tra private fields.
- Hieu luc policy duoc audit lai o Phase 4 va Phase 12.
