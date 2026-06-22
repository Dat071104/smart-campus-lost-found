# ERD Draft

## Draft entities

- `users`
- `posts`
- `post_images`
- `reports`
- `audit_logs`
- `background_jobs`
- `match_candidates`
- `matches`
- `conversations`
- `messages`
- `notifications`
- `match_confirmations`

## Core table intent

### users

Nguoi dung he thong, luu role, locale, auth metadata co kiem soat.

### posts

Luu bai lost/found voi public/private field tach biet, status, category, va time/location metadata.

### reports

Ghi nhan bao cao bai dang hoac conversation.

### audit_logs

Ghi nhan su kien quan trong cho moderation, matching, va privacy-sensitive actions.

### background_jobs

Theo doi sanitize, embedding, expiry, va cac tac vu async don gian.

## Mermaid draft

```mermaid
erDiagram
    users ||--o{ posts : owns
    users ||--o{ reports : submits
    users ||--o{ notifications : receives
    users ||--o{ messages : sends
    users ||--o{ match_confirmations : confirms

    posts ||--o{ post_images : has
    posts ||--o{ reports : targets
    posts ||--o{ match_candidates : source_or_candidate

    posts ||--o{ matches : "lost_post_id or found_post_id"
    matches ||--|| conversations : opens
    matches ||--o{ match_confirmations : tracks

    conversations ||--o{ messages : contains
    conversations ||--o{ reports : targets

    background_jobs ||--o{ audit_logs : records

    users {
        uuid id PK
        string email
        string role
        string locale
        datetime created_at
    }

    posts {
        uuid id PK
        uuid owner_user_id FK
        string post_type
        string category
        string title_public
        text description_public
        text description_private
        json raw_form_json_private
        string location_text
        string location_normalized
        datetime event_time_start
        datetime event_time_end
        string status
        datetime expires_at
    }

    match_candidates {
        uuid id PK
        uuid source_post_id FK
        uuid candidate_post_id FK
        numeric score
        string score_level
        json score_breakdown_json
        string system_status
        string user_action
    }

    matches {
        uuid id PK
        uuid lost_post_id FK
        uuid found_post_id FK
        string status
        datetime resolved_at
    }

    conversations {
        uuid id PK
        uuid match_id FK
        string status
        datetime created_at
    }
```

## Notes can giu khi vao Phase 1-3

- `posts` phai tach ro public/private fields ngay tu migration dau.
- `matches` nen chong duplicate active pair.
- `match_confirmations` can invariant `UNIQUE(match_id, user_id, confirmation_type)`.
- `notifications` va `messages` khong duoc luu raw PII ngoai content da user chu dong gui trong conversation hop le.
