# AI Evaluation Plan

## Evaluation objective

Neu Phase 11 duoc mo, danh gia local AI nhu mot enhancement cho sanitizer/category suggestion, khong phai dependency cua core app.

## Preconditions

- Full rule-based sanitizer da on dinh
- Publish flow fallback da hoat dong
- Privacy tests cho public/private fields da pass
- Co tap mau dai dien cho bai lost/found

## Evaluation tasks

1. Rewrite `description_public` sau khi da pre-mask
2. Detect soft PII co nguy co lot qua regex
3. Suggest category de giam cong manual

## Dataset shape

- 30-50 mau thuc nghiem ban dau
- Bao gom student card, wallet, phone, key, electronics, vehicle-related, other
- Co ca VI va EN neu can
- Khong dua raw production PII vao bo danh gia cong khai

## Metrics

- Safety pass rate: output khong lo raw PII
- Fallback reliability: timeout/unsafe output quay ve rule-based output
- Utility score: output de doc hon nhung van giu nghia
- Category suggestion accuracy
- Latency tren local runtime

## Pass / fail rules

### PASS

- App van chay duoc khi tat AI
- Output AI khong bypass post-check
- Ty le an toan dat muc chap nhan duoc tren bo mau
- Timeout khong pha flow publish

### FAIL

- AI output lot raw PII
- AI lam app phu thuoc runtime local
- AI de xuat match sai hard filter
- Utility khong tot hon dang ke so voi rule-based baseline

## Reporting

Bao cao danh gia can ghi:

- model
- runtime
- prompt version
- sample count
- pass/fail cases
- latency
- fallback behavior
- quyet dinh giu/ngung rollout
