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
| AUTH_MODE | `jwt` (login) or `dev` (X-User header, tests only; refused in production) | jwt |
| JWT_SECRET | Signs login tokens; at least 32 characters, required | none (API refuses to start) |
| JWT_TTL_MINUTES | Token lifetime | 60 |

## Steps
1. `cp .env.example .env`; fill in secrets (generate WEBHOOK_SECRET and JWT_SECRET as shown there).
2. `make up` (or `docker compose up --build -d`)
3. `make seed` (demo data, non-production only; also loads customers into the identity provider)
4. `export WEBHOOK_SECRET=<same value>` then `make smoke` (bash; Git Bash works on Windows)
5. Open http://localhost:3000 and sign in (see Users)

If the stack never becomes healthy, check `docker compose logs api`: a missing or short
`JWT_SECRET` stops the API at startup with a clear message.

## Users
Demo data creates `maria` (agent) and `james` (supervisor) with password `demo-password`.
For anything real: `docker compose exec api python create_user.py <name> <agent|supervisor>`
and never run `seed.py` (it refuses when APP_ENV=production).

## Migrations
The API container runs `alembic upgrade head` on start. After changing a model:
`alembic revision --autogenerate -m "describe change"`, review it, commit it.
CI fails if models and migrations disagree. Local development (`APP_ENV=dev`, the default)
still creates tables on startup.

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
- Browser stores the JWT in localStorage, which is readable by any XSS. An httpOnly cookie
  with CSRF protection is the next step.
- Login throttling is in-memory and per process. Use a shared store behind multiple workers.
  It also lets an attacker lock a known username out for a few minutes.
- No SSO/OIDC, MFA, token revocation, or password reset. Disabling a user works immediately;
  tokens otherwise expire after 60 minutes.
- No rate limiting on other routes, no TLS (use a reverse proxy), no secrets manager.
- Ticket text goes to a third-party LLM. Check data terms and add PII redaction first.
- Webhook intake is synchronous. At scale, queue it and investigate in the background.
- The injection screen is a heuristic. It catches obvious phrasing only: in the eval, a
  leetspeak injection on an eligible account got past both the model and the screen and
  reached the approval queue (see `services/api/evals/report.md`).
- No tracing or metrics export yet (OpenTelemetry was in the original plan).
- The identity-provider simulator and its admin endpoints are for demos only.
