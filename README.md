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

## Evaluation
25 scenarios, including adversarial cases. Full report: `evals/report.md`
| Metric | Result |
|---|---|
| System accuracy | _from report_ |
| Unsafe unlocks reaching approval | _from report_ |
| Cases rescued by policy | _from report_ |

## Known limitations
_List the real failures from the report and what you'd do next._

## Run it
Backend: `cd services/api && python seed.py && uvicorn app.main:app`
Frontend: `cd apps/web && pnpm dev`
Tests: `pytest -q`
