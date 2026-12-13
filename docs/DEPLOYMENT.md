# Deploying Ramp

## Requirements
Docker with Compose, an OpenRouter API key, a host that can run four containers.
`make` is optional; each target is a single `docker compose` command (see `Makefile`).

## Configuration
| Variable | Purpose | Default |
|---|---|---|
| DATABASE_URL | SQLAlchemy URL | SQLite (dev), Postgres in compose |
| OPENROUTER_API_KEY | LLM access | none (investigations fail without it) |
| OPENROUTER_MODEL | Agent model | openai/gpt-4o-mini |
| CORS_ORIGINS | JSON list of allowed web origins | ["http://localhost:3000","http://127.0.0.1:3000"] |
| APP_ENV | `production` blocks the destructive seed script | demo |
| PUBLIC_API_URL | API address the browser calls (build-time) | http://localhost:8000 |
| IDP_PROVIDER | `mock` or `http` | mock (http in compose) |
| IDP_BASE_URL / IDP_API_TOKEN | Customer identity provider | simulator in compose |
| IDP_WEBHOOK_SECRET | Verifies identity-provider webhooks | dev value; override |
| WEBHOOK_SECRET | Enables signed ticket intake | none (intake disabled) |

## Steps
1. `cp .env.example .env`; fill in secrets (generate WEBHOOK_SECRET as shown there).
2. `make up` (or `docker compose up --build -d`)
3. `make seed` (demo data, non-production only; also loads customers into the identity provider)
4. `export WEBHOOK_SECRET=<same value>` then `make smoke` (bash; Git Bash works on Windows)
5. Open http://localhost:3000

## Integration contracts
**Ticket webhook** `POST /webhooks/tickets`: JSON with external_id, account_email,
sender_email, subject, body. Headers `X-Timestamp` (unix seconds) and
`X-Signature: sha256=HMAC_SHA256(secret, timestamp + "." + raw_body)`.
Requests older than 5 minutes are rejected; duplicate external_ids are ignored.

**Identity provider** `POST /v1/users/{email}/unlock` with `Authorization: Bearer <token>`
and an `Idempotency-Key` header. A repeated key must return the stored result.

**Identity-provider events** `POST /api/webhooks/idp`: JSON `{id, type, data: {email, ...}}`
with header `X-Idp-Signature: t=<unix>,v1=HMAC_SHA256(secret, t + "." + raw_body)`.
Types: `user.locked`, `user.suspended`, `user.unlocked`. Duplicate ids are ignored.

## Adapting to a new customer
1. Write one adapter class in `app/idp.py` and select it with IDP_PROVIDER.
2. Tune rules in `app/policy.py` (thresholds, allowed actions).
3. Map roles to actions in `app/auth.py` (ACTION_ROLES).
4. Load their policy documents into the `documents` table.
5. Point their support platform's webhook at `/webhooks/tickets`.

## Not production-ready yet
- Auth is an `X-User` header stand-in. Anyone who can reach the API can act as a supervisor.
  Do not expose this to the public internet. Replace with OIDC/JWT first.
- Schema comes from `create_all`; a real deployment needs Alembic migrations.
- No rate limiting, TLS, or secrets manager (use a reverse proxy and a vault).
- Ticket text goes to a third-party LLM. Check data terms and add PII redaction first.
- Webhook intake is synchronous. At scale, queue it and investigate in the background.
- A crash after the provider unlocks but before our commit leaves the approval marked
  `failed`. The idempotency key makes a retry safe, but there is no retry button yet.
- The identity-provider simulator and its admin endpoints are for demos only.
