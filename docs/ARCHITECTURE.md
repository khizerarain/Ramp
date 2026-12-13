# Architecture

## Principle
The AI proposes. Deterministic code enforces. Humans approve. Everything is logged.

## Components
| Component | Tech | Role |
|---|---|---|
| Web | Next.js | Tickets, reports, approval queue, audit log |
| API | FastAPI | Ticket intake, agent, policy, approvals, actions |
| Database | Postgres (SQLite in local dev) | Customers, tickets, investigations, approvals, audit |
| LLM | OpenRouter | Tool-calling investigation agent |
| Identity provider | REST adapter (`app/idp.py`) | The customer system that actually unlocks accounts |
| Support platform | Signed webhook (`app/intake.py`) | Sends new tickets into Ramp |

## Flow
```mermaid
sequenceDiagram
  participant SP as Support platform
  participant API as Ramp API
  participant AG as Agent (LLM)
  participant PO as Policy layer
  participant H as Supervisor
  participant IDP as Identity provider
  SP->>API: signed webhook (ticket)
  API->>AG: investigate (3 scoped tools)
  AG-->>API: report + proposed action
  API->>PO: enforce(report)
  PO-->>API: final action + overrides
  API->>H: approval request
  H->>API: approve (role checked)
  API->>PO: re-check policy at execution
  API->>IDP: unlock (Idempotency-Key)
  IDP-->>API: signed webhook (user.unlocked)
  API-->>H: executed, audit logged
```

The identity provider also pushes `user.locked` and `user.suspended` events, so Ramp's view
of an account stays current between the AI's proposal and the human's approval.

## Data model
customers, tickets (source, external_id unique), documents, investigations (report JSON),
approvals (status, idempotency_key unique), webhook_events (event_id unique),
audit_log (actor, event, entity, details).

## Threat model
| Threat | Control | Residual risk |
|---|---|---|
| Prompt injection in ticket text | Untrusted-input framing, policy layer, human approval, adversarial eval cases | An injection on an otherwise eligible account is only stopped by the model and the human |
| Identity spoofing | Sender-vs-account email check in policy, UI warning | Lookalike domains rely on exact match only |
| Agent used to approve its own action | Server-side role checks, denied attempts audited | Auth is a header stand-in |
| Double execution | Conditional UPDATE claim, idempotency key sent to provider | None known on the approval path |
| Stale approval | Policy re-checked at execution; provider suspension webhooks update state | None known |
| Forged or replayed webhook | HMAC, 5-minute timestamp window, de-duplication by unique ID, ticket intake fails closed with no secret | No secret rotation |
| Oversized webhook fields | Length validation before the database (Postgres enforces column sizes) | None known |
| Provider outage | Bounded retries on 429/5xx only, then fail closed and escalate | No automatic retry flow |
| Customer data sent to the LLM | Tools scoped to the ticket's own customer | No PII redaction yet |
