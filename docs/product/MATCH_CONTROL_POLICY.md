# Match Control Policy

## Policy objective

Dam bao matching minh bach, co the giai thich, va an toan cho privacy. Matching chi la co che de xuat va ho tro bat dau hoi thoai, khong tu y xac nhan tra do.

## Hard filters

Moi candidate phai pass toan bo cac dieu kien sau:

- `lost` chi match voi `found`
- `found` chi match voi `lost`
- Khong match bai cung `owner_user_id`
- Loai tru post `returned`, `hidden`, `expired`
- Category phai tuong thich
- Nhan cua thoi gian phai hop ly

## Score components

- `category_score`
- `location_score`
- `time_score`
- `keyword_score`
- `identity_score_if_available`

## Candidate model

`match_candidates`

- `source_post_id`
- `candidate_post_id`
- `score`
- `score_level`
- `score_breakdown_json`
- `system_status`
- `user_action`

## Threshold policy

| Score | Action |
| --- | --- |
| `< 50` | Bo qua, khong tao candidate |
| `50-69` | Weak candidate, hien neu can nhung khong duoc start tu dong |
| `70-84` | Medium candidate, cho phep user chu dong Start matching |
| `>= 85` | High candidate, co the auto-suggest neu la candidate duy nhat |

## Automation limits

- Score 58% khong tao match.
- Score 76% chi duoc hien candidate; user phai tu start.
- Score 91% cung chi la auto-suggest, khong tu resolve.
- Medium score khong duoc auto-create match.

## Match creation gate

Khi user bam Start matching:

1. Backend validate lai hard filters.
2. Kiem tra cap bai chua co duplicate active match.
3. Tao match, conversation, notification, audit log trong cung transaction.
4. Neu mot buoc loi, rollback tat ca.

## Explainability

Moi candidate phai co `score_breakdown_json` de cho biet ly do.

Toi thieu nen giai thich:

- category co trung hay khong
- vi tri co gan hay khong
- thoi gian co hop ly hay khong
- tu khoa mo ta co tuong dong hay khong
- identity hint co tro giup hay khong

## Exclusions

- Bai `returned`, `hidden`, `expired` khong nam trong matching.
- Conversation `reported` khong duoc auto-resolve.
- AI khong duoc tu thay doi threshold.

## Audit points

- Threshold behavior kiem thu o Phase 6.
- Transaction safety kiem thu o Phase 7.
- Dual confirmation audit lai o Phase 8.
