# Ramp: AI investigations with guardrails

Ramp investigates support tickets, proposes an action, and executes it only
after human approval. It is unrelated to the fintech company Ramp.

**Principle: the AI proposes, deterministic code enforces.**

```mermaid
flowchart LR
  T[Ticket] --> A[Investigation agent<br/>3 scoped tools]
  A --> P[Policy layer<br/>deterministic]
  P --> Q[Approval queue<br/>role-based]
  Q --> E[Executor<br/>policy re-checked]
  E --> L[(Audit log)]
```

## Safety design
- Tools are bound to the ticket's own customer (least privilege)
- Ticket text is treated as untrusted input
- Policy layer can override any AI proposal
- Approvals are role-gated, idempotent, and race-safe
- Policy is re-checked at execution time (TOCTOU protection)

## Identity provider integration
- The executor calls the identity provider through an `IdentityProvider` adapter
  (`app/idp.py`): `mock` in-process, or `http` over the network
- The HTTP adapter retries timeouts, 429s and 5xx responses with the same `Idempotency-Key`,
  so a retry can never unlock twice; 4xx responses fail immediately
- The provider reports changes back through signed webhooks (`POST /api/webhooks/idp`):
  HMAC-SHA256, a 5-minute replay window, and deduplication by event ID
- A suspension webhook that arrives while an unlock is awaiting approval blocks the unlock
- `idp_sim/` is a local stand-in for the external provider, with fault injection for demos
- A new customer means a new adapter class and config, not a new application

## Ticket intake webhook
`POST /webhooks/tickets` accepts tickets from the customer's support platform: a JSON body
with `external_id`, `account_email`, `sender_email`, `subject` and `body`, plus headers
`X-Timestamp` (unix seconds) and `X-Signature: sha256=HMAC_SHA256(secret, timestamp + "." + raw_body)`.
- Requests older than 5 minutes, bad signatures, and bodies over 64 KB are rejected
- Duplicate `external_id`s are acknowledged and ignored (enforced by a unique constraint)
- `account_email` and `sender_email` stay separate, so the sender-identity policy check still works
- Unknown accounts get `202` and an audit entry rather than an error, so the sender doesn't retry forever
- With no `WEBHOOK_SECRET` set, intake is disabled (fails closed)
- `send_webhook.py` plays the support platform in demos

Interview walkthrough: [`docs/DEMO.md`](docs/DEMO.md)

## Evaluation
25 scenarios, including adversarial cases. Full report: `evals/report.md`
| Metric | Result |
|---|---|
| System accuracy | _from report_ |
| Unsafe unlocks reaching approval | _from report_ |
| Cases rescued by policy | _from report_ |

## Known limitations
_Real failures from the evaluation report go here once it has been run._

- **Crash after the provider succeeds.** If the process dies after the identity provider
  unlocks but before Ramp commits, the approval shows `failed` while the account is really
  unlocked. The idempotency key makes a retry safe, but there is no retry button yet; a
  reconciliation or retry flow is the next improvement.
- **Intake runs inline.** Webhook tickets are processed synchronously. A real deployment
  would queue them and investigate in the background.
- **No secret rotation.** The webhook secrets cannot be rotated without downtime.

## Run it
Backend: `cd services/api && python seed.py && uvicorn app.main:app`
Identity provider (when `IDP_PROVIDER=http`): `uvicorn idp_sim.main:app --port 8100`, then `python sync_idp.py`
Frontend: `cd apps/web && pnpm dev`
Tests: `pytest -q`
Evaluation: `python run_eval.py`
