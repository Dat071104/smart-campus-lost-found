# Secret Management — Scope & Boundary

## Honest assessment

**Cloud secret rotation is NOT implemented in this repository.**

This repo contains no integration with a cloud secret manager (HashiCorp Vault,
AWS Secrets Manager, Azure Key Vault, GCP Secret Manager, or any similar service).
There is no cloud-managed secret lifecycle, no deployment-time secret rotation, and no
audit trail for secret access outside the application's own audit-log tables.

What IS implemented:

1. **Environment-variable based secrets** — all credentials (JWT_SECRET_KEY,
   DEEPSEEK_API_KEY, POSTGRES_PASSWORD, REDIS_URL if used) are loaded from
   environment variables at process startup via `pydantic-settings`.

2. **Fail-fast validation for JWT in production** — when `APP_ENV=production` and
   `JWT_SECRET_KEY` is still the insecure default
   (`change-me-in-local-env-please-use-32-plus`), the application refuses to start.

3. **No default for DEEPSEEK_API_KEY** — the DeepSeek API key is `None` by default
   (no empty string, no placeholder), so any code path that uses it before it is
   explicitly set will fail in a controlled way.

4. **Bounded hosted-AI request failover** â€” numbered local-only key slots are
   supported for DeepSeek, GLM and Gemini. A `401`, `403`, or `429` moves to the
   next configured slot in the same request. A timeout or 5xx cools that slot and
   moves to the next provider (then local Ollama where configured). This is not
   cloud secret rotation and does not bypass provider quota or policy.

---

## What a production deploy needs (out of scope for this repo)

| Capability | Needed for | Status |
|---|---|---|
| Cloud secret manager integration | Vault/AWS/GCP/Azure — single source of truth for secrets | Not implemented |
| Automated rotation | Rotate DEEPSEEK_API_KEY or JWT_SECRET_KEY without downtime | Not implemented |
| Hosted AI slot failover | Bounded retry/cooldown across local numbered provider keys | Implemented; process-local |
| Secret audit trail | Who accessed which secret, when | Not implemented |
| Encryption at rest for .env files | Prevent plaintext secrets on disk | Not implemented |
| Secrets in CI/CD | Inject secrets at build/deploy time without exposing them in logs | Out of scope |

---

## What operators CAN do today

### Manual rotation of JWT_SECRET_KEY

```bash
# 1. Generate a new key
NEW_KEY=$(openssl rand -base64 48 | tr -d '\n')

# 2. Update environment variable
export JWT_SECRET_KEY="$NEW_KEY"

# 3. Restart the backend
docker compose -f infra/docker-compose.yml restart backend

# 4. All existing tokens are now invalid (users must re-login).
#    This is expected — JWT secret rotation is intentionally destructive of
#    existing sessions.
```

### Manual rotation of DEEPSEEK_API_KEY

```bash
# 1. Obtain a new key from the DeepSeek console
# 2. Update environment
export DEEPSEEK_API_KEY="sk-<new-key>"

# 3. Restart the backend
docker compose -f infra/docker-compose.yml restart backend

# 4. Verify the new key works (if AI is enabled):
curl -s http://localhost:8000/api/v1/health/ready
```

### Manual rotation of POSTGRES_PASSWORD

Requires updating both the `db` service environment and the `DATABASE_URL` in the
`backend` service. This is a two-service restart:

```bash
# 1. In infra/.env, update:
#    POSTGRES_PASSWORD=<new-password>
#    DATABASE_URL=postgresql+psycopg://postgres:<new-password>@db:5432/campus_lost_found

# 2. Restart both services
docker compose -f infra/docker-compose.yml up -d --force-recreate db backend
```

---

## What a cloud secret integration would look like (future work)

A hypothetical future phase would:

1. Add a dependency on a secret-manager client library (e.g., `boto3` for AWS,
   `hvac` for Vault).
2. Add a `SecretsManager` Protocol and two implementations:
   - `EnvSecretsManager` (current, for dev/test)
   - `CloudSecretsManager` (for production, fetches at startup and optionally
     polls for rotation)
3. Add a startup healthcheck that fails if required secrets cannot be resolved.
4. Add a `/admin/secrets/rotate` endpoint or a separate rotation script that
   updates both the secret manager and triggers a rolling restart.

None of this is implemented or planned in the current roadmap.
