# MVP Scope

## MVP release objective

Phat hanh mot web app co the demo end-to-end quy trinh lost/found trong khuon vien truong, giu an toan PII, va khong phu thuoc AI de van hanh.

## In scope theo capability

| Area | Bat buoc cho MVP | Ghi chu |
| --- | --- | --- |
| Auth | Yes | JWT/session; Google OAuth optional |
| Bilingual UI | Yes | VI/EN voi locale persistence |
| Draft post | Yes | Draft khong auto-publish |
| Sanitized preview | Yes | User phai xem preview truoc publish |
| Public feed/search/filter | Yes | Chi hien bai active |
| Basic matching | Yes | Hard filters + metadata score + threshold |
| Chat text | Yes | Polling truoc, WebSocket de sau |
| Notifications in app | Yes | Khong chua raw PII |
| Dual confirmation | Yes | 4 confirmations duy nhat |
| Admin moderation | Yes | Report queue, hide/restore, audit log |
| Image upload | Yes | Privacy scope, MIME/size validation |
| Semantic matching | Nice-to-have in later MVP stage | Phase 10, fallback bat buoc |
| Local AI sanitizer | Optional enhancement | Phase 11 |

## Out of scope cho MVP core

- OCR trich xuat thong tin giay to
- Fine-tuning model
- Native mobile app
- Push notification, Firebase, Zalo, Web Push
- Full real-time socket architecture
- Separate vector database

## Required user journeys

1. Nguoi dung tao bai lost/found dang draft.
2. Backend sanitize thong tin nhay cam va tra preview cong khai.
3. Nguoi dung xac nhan publish.
4. Feed cong khai hien bai active da mask.
5. He thong tao candidate match dung threshold.
6. User chu dong start matching tu candidate hop le.
7. Hai ben trao doi qua chat.
8. Hai ben cung xac nhan item + handover, he thong resolve va archive.
9. Bai bi report co the duoc admin hide/restore.

## Must-not-break rules

- Sensitive data chi ton tai trong private fields.
- Search, feed, detail, notification khong duoc lo raw PII.
- Medium score khong auto-create match.
- Same user khong tu match chinh minh.
- Returned/hidden/expired khong nam trong active feed va matching.

## Release gate

MVP duoc coi la pass khi:

- Demo core chay khong can sua DB thu cong
- Privacy gates pass
- Matching threshold dung theo policy
- Conversation access control dung
- VI/EN smoke check pass neu scope song ngu duoc giu
