# Product Scope

## Muc tieu san pham

Campus Lost & Found la ung dung web uu tien privacy cho bai dang do that lac/truy tim do nhat trong khuon vien truong. San pham cho phep nguoi dung tao bai dang, duoc sanitize truoc khi cong khai, tim bai lien quan, va trao doi qua chat de xac nhan tra do.

## Nguyen tac cot loi

- MVP phai chay duoc ma khong can OCR, fine-tuning, push notification, Firebase, Zalo, Web Push, native mobile app, hay local AI.
- Rule-based masking la source of truth cho noi dung cong khai.
- Local AI chi la enhancement tuy chon, khong phai dependency.
- Public APIs khong bao gio tra private fields.
- Raw sensitive data chi duoc luu trong private fields.

## Doi tuong nguoi dung

- Student/người dung thuong tao bai lost/found va theo doi match.
- Admin xu ly report, an/hien bai, va xem audit logs.

## Demo Core

Day la nhung luong toi thieu de chay demo thuyet phuc, co the nam rai tu cac phase sau:

1. Tao bai lost/found dang draft.
2. Backend sanitize va tao preview cong khai.
3. User xac nhan publish.
4. Public feed hien bai active da mask.
5. Matching de xuat candidate co score breakdown.
6. User bat dau matching thu cong tu candidate hop le.
7. Chat noi bo giua hai ben.
8. Du 4 xac nhan duy nhat thi tu dong resolve va archive.

## Full MVP

Nhung nang luc can co de san pham van hanh hop ly trong pham vi MVP:

- Auth bang JWT/session; Google OAuth la tuy chon.
- User locale va UI song ngu VI/EN.
- Smart form tao bai lost/found theo category.
- Rule-based masking, preview, publish gate.
- Public feed, filter, search, my posts.
- Matching co hard filters, threshold, va explainability.
- Match creation an toan trong transaction.
- Conversation text, notifications trong app, mark read.
- Dual confirmation va auto archive.
- Upload image voi privacy scope phu hop.
- Admin report queue, hide/restore post, audit log.
- Expiry 30 ngay, extend toi da 3 lan.

## Future Work

Nhung muc sau chi duoc lam khi Full MVP on dinh:

- Semantic matching bang pgvector neu can nang cao recall.
- Local AI sanitizer/category suggestion sau khi co benchmark.
- vLLM thay cho Ollama neu throughput thuc te yeu cau.
- Fine-tuning qua LoRA/QLoRA sau khi benchmark chung minh prompt-only khong du.
- OCR cho tai lieu neu co case va policy ro rang.
- Push notification, WebSocket, native mobile app.

## Explicit Non-Goals cho Phase 00 va MVP som

- Khong lam giao dien polish chi tiet.
- Khong xay separate vector database.
- Khong de AI tu quyet dinh publish hay create match.
- Khong expose private data trong feed, detail, notification, hay logs.

## Boundary theo phan he

### Public Surface

- `title_public`
- `description_public`
- metadata da qua sanitize
- chi hien bai `active`

### Private Surface

- `description_private`
- `raw_form_json_private`
- thong tin danh tinh nhay cam
- tai lieu/chung cu private

## Scope Gate cho Phase 00

- Tach ro Demo Core / Full MVP / Future Work
- Khong mo ta AI, OCR, hay fine-tune la mandatory cho app chay
- Chot public/private data boundary truoc khi code
