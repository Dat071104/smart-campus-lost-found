# Demo Script

Phase 12D note: `docs/demo/DEMO_PLAYBOOK.md` is the authoritative repeatable
demo playbook. This file is retained as the older scenario outline.

## Demo objective

Chung minh ung dung co the xu ly lost & found an toan ma khong can chinh tay DB hay bat AI local.

## Demo prerequisites

- Seed data va account demo san sang
- App chay local bang Docker Compose hoac script Phase 1+
- Locale switcher hoat dong
- Logging khong lo PII

## Scenario 1 - Lost student card den resolve

1. User A tao bai lost cho student card o dang draft.
2. User A nhap thong tin private nhan dang.
3. Backend sanitize va hien preview cong khai da mask.
4. User A confirm publish.
5. User B da co bai found student card tu truoc.
6. He thong tao high candidate co score breakdown.
7. User A hoac B Start matching.
8. Conversation duoc tao.
9. Hai ben gui tin nhan text.
10. Hai ben lan luot xac nhan `item_is_correct` va `handover_completed`.
11. Match resolve; hai bai chuyen `returned`; conversation archive.

## Scenario 2 - Wallet medium match

1. Tao bai lost wallet va found wallet co do tuong dong vua phai.
2. He thong hien medium candidate.
3. Khong co auto match.
4. User tu chu dong bat dau matching.

## Scenario 3 - Low match

1. Tao cap bai co score duoi 50.
2. Xac nhan khong tao conversation.

## Scenario 4 - Report va admin moderation

1. User report mot bai hoac conversation.
2. Admin vao report queue.
3. Admin hide post.
4. Admin restore post.
5. Audit log ghi nhan hanh dong.

## Scenario 5 (future) — Image PII warning and redaction (Phase 12B/13)

1. User uploads a photo of a found student card.
2. System detects `category=student_card` and shows privacy warning.
3. User chooses "Create redacted public copy."
4. User previews image, draws rectangles over student name and ID, confirms.
5. Backend generates redacted derivative with opaque black rectangles.
6. Public feed shows redacted image. Original stays private.
7. In chat, participants can still view the original for verification.
8. Unauthenticated user trying to access original image gets 403.

**Note**: This scenario is for the future image redaction phase.
It is not required for the current MVP demo.

## Scenario 6 — VI/EN switch

1. Doi locale sang `en`.
2. Chay qua shell/feed/form/chat co ban.
3. Xac nhan message key duoc dich dung.

## Success criteria

- Demo chay lien mach, khong can sua DB thu cong.
- Feed khong lo raw PII.
- Matching threshold dung.
- Non-participant khong xem duoc conversation.
- Admin thao tac duoc report/hide/restore.
