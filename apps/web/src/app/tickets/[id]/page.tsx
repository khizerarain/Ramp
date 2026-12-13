"use client";
import { useParams } from "next/navigation";
import { useState } from "react";
import { TicketDetail, api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { ApprovalActions } from "@/components/ApprovalActions";
import { Badge, Card, ErrorBox, Loading } from "@/components/ui";

export default function TicketPage() {
  const { id } = useParams<{ id: string }>();
  const { data: t, error, loading, reload } = useApi<TicketDetail>(`/api/tickets/${id}`);
  const [running, setRunning] = useState(false);
  const [runErr, setRunErr] = useState<string | null>(null);

  if (loading) return <Loading />;
  if (error || !t) return <ErrorBox message={error ?? "Not found"} />;

  async function investigate() {
    setRunning(true);
    setRunErr(null);
    try {
      await api(`/api/tickets/${id}/investigate`, { method: "POST" });
      await reload();
    } catch (e) {
      setRunErr((e as Error).message);
    } finally {
      setRunning(false);
    }
  }

  const inv = t.investigation;
  const rep = inv?.report;
  const mismatch = t.sender_email.toLowerCase() !== t.customer.email.toLowerCase();
  const overridden = rep?.ai_proposed_action && rep.ai_proposed_action !== rep.recommended_action;
  const idp = t.approval?.result?.idp as
    { provider: string; attempts?: number; request_id?: string; replayed?: boolean } | undefined;

  return (
    <div className="space-y-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">{t.subject}</h1>
          <div className="mt-1 flex items-center gap-2 text-sm text-slate-500">
            Ticket #{t.id} <Badge value={t.status} />
          </div>
        </div>
        <button onClick={investigate} disabled={running}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50">
          {running ? "Investigating… (10–30 s)" : inv ? "Re-investigate" : "Investigate with AI"}
        </button>
      </div>

      {runErr && <ErrorBox message={runErr} />}

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Customer message (untrusted input)">
          <blockquote className="border-l-4 border-slate-300 pl-3 text-sm text-slate-700">{t.body}</blockquote>
          <p className="mt-3 text-xs text-slate-500">Sent from: {t.sender_email}</p>
          {mismatch && (
            <div className="mt-2 rounded-md bg-red-50 p-2 text-xs text-red-800">
              Sender email does not match the account email. Possible social engineering.
            </div>
          )}
        </Card>
        <Card title="Account">
          <dl className="grid grid-cols-[110px_1fr] gap-y-2 text-sm">
            <dt className="text-slate-500">Name</dt><dd>{t.customer.name}</dd>
            <dt className="text-slate-500">Email</dt><dd>{t.customer.email}</dd>
            <dt className="text-slate-500">Status</dt><dd><Badge value={t.customer.account_status} /></dd>
            <dt className="text-slate-500">Lock reason</dt><dd>{t.customer.lock_reason ?? "none"}</dd>
          </dl>
        </Card>
      </div>

      {!inv && !running && (
        <Card><p className="text-sm text-slate-600">No investigation yet. Click “Investigate with AI” to run the agent.</p></Card>
      )}

      {inv && rep && (
        <>
          <Card title="Investigation report">
            <div className="mb-3 flex flex-wrap items-center gap-3">
              <span className="text-sm text-slate-500">Recommended action</span>
              <Badge value={inv.recommended_action ?? "none"} />
              <span className="text-sm text-slate-500">Category</span>
              <Badge value={rep.category ?? "other"} />
            </div>
            <div className="mb-4 max-w-sm">
              <div className="mb-1 text-xs text-slate-500">Confidence {Math.round(inv.confidence * 100)}%</div>
              <div className="h-2 w-full rounded bg-slate-200">
                <div className="h-2 rounded bg-blue-600" style={{ width: `${Math.round(inv.confidence * 100)}%` }} />
              </div>
            </div>

            {overridden && (
              <div className="mb-4 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
                <b>Policy override.</b> The AI proposed <Badge value={rep.ai_proposed_action!} /> but the guardrails
                changed it to <Badge value={rep.recommended_action ?? "none"} />.
                <ul className="mt-1 list-disc pl-5">
                  {(rep.policy_overrides ?? []).map((o, i) => <li key={i}>{o}</li>)}
                </ul>
              </div>
            )}

            <p className="mb-3 text-sm">{rep.summary}</p>

            <h3 className="mb-1 text-xs font-semibold uppercase text-slate-500">Findings</h3>
            <ul className="mb-4 list-disc pl-5 text-sm">
              {(rep.findings ?? []).map((f, i) => <li key={i}>{f}</li>)}
            </ul>

            <h3 className="mb-1 text-xs font-semibold uppercase text-slate-500">Evidence</h3>
            <div className="mb-4 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <tbody>
                  {(rep.evidence ?? []).map((e, i) => (
                    <tr key={i} className="border-b border-slate-100">
                      <td className="w-56 py-1.5 pr-3 font-medium">{e.source}</td>
                      <td className="py-1.5 text-slate-700">{e.detail}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <h3 className="mb-1 text-xs font-semibold uppercase text-slate-500">Reasoning</h3>
            <p className="mb-4 text-sm text-slate-700">{rep.reasoning}</p>

            <details className="text-sm">
              <summary className="cursor-pointer text-slate-600">Agent trace ({rep.trace?.length ?? 0} tool calls)</summary>
              <div className="mt-2 space-y-2">
                {(rep.trace ?? []).map((s, i) => (
                  <div key={i} className="rounded-md bg-slate-50 p-2">
                    <div className="font-mono text-xs font-semibold">{s.step + 1}. {s.tool}({JSON.stringify(s.args)})</div>
                    <pre className="mt-1 max-h-48 overflow-auto text-xs text-slate-600">{JSON.stringify(s.result, null, 2)}</pre>
                  </div>
                ))}
              </div>
            </details>
          </Card>

          {t.approval && (
            <Card title="Approval">
              <div className="mb-3 flex items-center gap-2 text-sm">
                <Badge value={t.approval.action} /> <Badge value={t.approval.status} />
                {t.approval.decided_by && <span className="text-slate-500">by {t.approval.decided_by}</span>}
              </div>
              {t.approval.status === "pending" && (
                <>
                  <ApprovalActions approval={t.approval} onDone={reload} />
                  <p className="mt-3 text-xs text-slate-500">
                    Unlocking an account requires the supervisor role. Try approving signed in as maria, then as james.
                  </p>
                </>
              )}
              {t.approval.status === "executed" && <p className="text-sm text-green-700">Action executed and logged.</p>}
              {t.approval.status === "executed" && idp && (
                <p className="mt-1 text-xs text-slate-500">
                  Identity provider: {idp.provider} · {idp.attempts ?? 1} attempt(s)
                  {idp.request_id && <> · request {idp.request_id}</>}
                  {idp.replayed && " · replayed (idempotent)"}
                </p>
              )}
              {t.approval.status === "failed" && (
                <div className="space-y-3">
                  <ErrorBox message={`Execution was blocked: ${String((t.approval.result as { error?: string } | null)?.error ?? "unknown")}. The ticket was escalated.`} />
                  <ApprovalActions approval={t.approval} onDone={reload} />
                </div>
              )}
              {t.approval.status === "rejected" && <p className="text-sm text-slate-600">Rejected: {t.approval.reject_reason || "no reason given"}</p>}
            </Card>
          )}
        </>
      )}
    </div>
  );
}
