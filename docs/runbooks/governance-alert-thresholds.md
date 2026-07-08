# Governance Alert Thresholds and Operator Runbook

## Overview

This runbook covers the AI governance monitoring signals shipped in M3.5C:
- Structured log events for quota denial, budget breaker, IP rate limiting, and store failures
- Admin inspection endpoint (`GET /api/v1/admin/governance-status`)
- Health/readiness endpoint (`GET /api/v1/health/ready`)

There is no external alerting integration (PagerDuty, Slack, email). Alerts are
operator-visible via log aggregation and the admin endpoint.

---

## 1. Log Signals to Watch

All governance-related logs use the `app` logger (or `app.request` for request-scoped
lines). Log format is either `plain` (default) or `json` (`LOG_FORMAT=json`).

| Log message | Level | When it fires | What it means |
|---|---|---|---|
| `AI governance: IP rate limited.` | WARNING | Per-IP rate limit exceeded | A bot or aggressive user hitting from one IP |
| `AI governance: access code required.` | WARNING | No valid access-code redemption for user | User without active code tried hosted AI |
| `AI governance: budget breaker open.` | WARNING | Global daily call count > `AI_BUDGET_DAILY_CEILING` | Budget exhausted; all hosted AI blocked until next UTC day |
| `AI governance: user quota exceeded.` | WARNING | Per-user daily count > effective quota | User hit their daily limit |
| `AI governance: store error - failing closed (budget_breaker_open).` | ERROR | Unhandled store/DB exception during governance | Store (DB or Redis) unreachable; all hosted AI blocked |
| `Redis usage store: connection failed - falling back to fail-closed.` | ERROR | Redis `from_url()` or `ping()` raised | Redis is configured but unavailable |
| `Redis usage store: user quota INCR failed - returning overflow.` | ERROR | Redis `INCR` raised | Redis connection lost mid-operation |
| `Redis usage store: global budget INCR failed - returning overflow.` | ERROR | Redis `INCR` raised | Same as above, for global budget |
| `Redis usage store: global budget GET failed - no snapshot available.` | ERROR | Redis `GET` raised during admin observability | Admin budget snapshot is temporarily unavailable |
| `Redis usage store: IP rate INCR failed - denying request.` | ERROR | Redis `INCR` raised | Same as above, for IP rate window |

### Suggested alert thresholds

- Any governance/store `ERROR` log: page on-call, because hosted AI is blocked or degraded.
- `budget_breaker_open` before 12:00 UTC: notify the budget owner.
- `user_quota_exceeded` from more than 10 distinct users/day: review whether the quota is too low.

---

## 2. Admin Governance Status Endpoint

```
GET /api/v1/admin/governance-status
Authorization: Bearer <admin-jwt-token>
```

Returns:

```json
{
  "store_backend": "db",
  "quota_enabled": false,
  "redis": "not_configured",
  "budget_daily_ceiling": 1000,
  "budget_today_count": 0,
  "budget_today_cost": 0.0
}
```

| Field | Meaning |
|---|---|
| `store_backend` | `"db"` or `"redis"`; which store is selected |
| `quota_enabled` | Whether AI governance is active (`AI_QUOTA_ENABLED`) |
| `redis` | `"ok"`, `"unavailable"`, or `"not_configured"` |
| `budget_daily_ceiling` | Configured `AI_BUDGET_DAILY_CEILING` |
| `budget_today_count` | Actual calls counted today from the active backend (`db` row for DB mode, Redis snapshot for Redis mode) |
| `budget_today_cost` | Estimated cumulative cost today from the active backend |

Example:

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.edu","password":"AdminPass123!"}' \
  | jq -r '.access_token')

curl -s http://localhost:8000/api/v1/admin/governance-status \
  -H "Authorization: Bearer $TOKEN" | jq
```

---

## 3. Health and Readiness

```
GET /api/v1/health/ready
```

Returns HTTP 200 when both the database and, if configured, Redis are reachable.
Returns HTTP 503 with `status="degraded"` if either dependency is unavailable.

```json
{
  "status": "ok",
  "service": "campus-lost-found-api",
  "database": "ok",
  "store_backend": "db",
  "redis": "not_configured"
}
```

```json
{
  "status": "degraded",
  "service": "campus-lost-found-api",
  "database": "ok",
  "store_backend": "redis",
  "redis": "unavailable"
}
```

---

## 4. Store Backend Selection

- Default: `AI_STORE_BACKEND=db` - PostgreSQL stores all counters. No Redis needed.
- Redis: `AI_STORE_BACKEND=redis` - per-user quota, global budget, and IP rate counters move to Redis. Access-code state remains in PostgreSQL.

To enable Redis in the compose stack:

```bash
export AI_STORE_BACKEND=redis
export REDIS_URL=redis://redis:6379/0
docker compose -f infra/docker-compose.yml --profile redis up -d
```

When Redis is selected but unreachable:
- Hosted-AI governance fails closed: IP rate denies, user quota overflows, budget overflows.
- Mode 0 remains unaffected.

---

## 5. What Not to Watch

- `ip_rate_log` table size in DB mode: rows accumulate by window. Redis mode auto-expires them.
- Access-code plaintext: never persisted. Only SHA-256 hashes are stored.
