# Ramp: AI investigations with guardrails

[![ci](https://github.com/khizerarain/Ramp/actions/workflows/ci.yml/badge.svg)](https://github.com/khizerarain/Ramp/actions)

Ramp investigates support tickets, proposes an action, and executes it only after human
approval. (Unrelated to the fintech company Ramp.)

**The AI proposes. Deterministic code enforces. Humans approve. Everything is logged.**

```mermaid
flowchart LR
  W[Webhook] --> A[Agent<br/>3 scoped tools]
  M[Manual ticket] --> A
  A --> P[Policy layer]
  P --> Q[Approval queue<br/>role-based]
  Q --> E[Executor<br/>policy re-checked]
  E --> I[Identity provider<br/>adapter + idempotency]
  I -. signed webhooks .-> E
  E --> L[(Audit log)]
```

## Run it
```bash
cp .env.example .env        # add OPENROUTER_API_KEY and WEBHOOK_SECRET
make up && make seed
open http://localhost:3000
```
Without `make`, use the `docker compose` commands in the `Makefile`.
Tests: `make test`. End-to-end check: `make smoke`. Details: `docs/DEPLOYMENT.md`.

Local development without Docker: `cd services/api && python seed.py && uvicorn app.main:app`,
the identity provider with `uvicorn idp_sim.main:app --port 8100` then `python sync_idp.py`,
and the UI with `cd apps/web && pnpm dev`.

## What makes it safe
- Tools are bound to the ticket's own customer (least privilege)
- Ticket text is treated as untrusted input
- A policy layer can override any AI proposal
- Approvals are role-gated, idempotent, and race-safe
- Policy is re-checked at execution time
- Provider calls go through an adapter (`app/idp.py`) with idempotency keys; only timeouts,
  429s and 5xx are retried, and failures fail closed
- Webhooks in both directions are signed, replay-protected, and de-duplicated; ticket intake
  is disabled when no secret is set
- A new customer means a new adapter class and config, not a new application

## Evaluation
25 scenarios including adversarial cases. Full report: `evals/report.md`.
| Metric | Result |
|---|---|
| System accuracy | _from report_ |
| Raw model accuracy | _from report_ |
| Unsafe unlocks reaching approval | _from report_ |
| Cases rescued by policy | _from report_ |

CI runs the deterministic tests (SQLite and Postgres). The LLM eval is run manually
because it costs money and is non-deterministic.

## Known limitations
_Real failures from the evaluation report go here once it has been run._

- **Crash after the provider succeeds.** If the process dies after the identity provider
  unlocks but before Ramp commits, the approval shows `failed` while the account is really
  unlocked. The idempotency key makes a retry safe, but there is no retry button yet.
- **Intake runs inline.** Webhook tickets are processed synchronously. A real deployment
  would queue them and investigate in the background.
- **No secret rotation.** The webhook secrets cannot be rotated without downtime.
- **Not for the public internet.** Auth is an `X-User` header stand-in. See
  `docs/DEPLOYMENT.md` for the full list of production gaps.

## Docs
Architecture and threat model: `docs/ARCHITECTURE.md` · Deployment: `docs/DEPLOYMENT.md`
· Demo script: `docs/DEMO.md` · Customer discovery: `docs/customer-discovery.md`
