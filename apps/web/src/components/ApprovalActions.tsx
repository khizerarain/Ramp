"use client";
import { useState } from "react";
import { Approval, api } from "@/lib/api";
import { ErrorBox } from "@/components/ui";

const LABELS: Record<string, string> = {
  unlock_account: "Approve unlock",
  escalate_to_human: "Confirm escalation",
  reply_with_guidance: "Approve reply",
};

export function ApprovalActions({ approval, onDone }: { approval: Approval; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");

  async function act(kind: "approve" | "reject" | "retry") {
    setBusy(true);
    setErr(null);
    try {
      await api(`/api/approvals/${approval.id}/${kind}`, {
        method: "POST",
        body: kind === "reject" ? JSON.stringify({ reason }) : undefined,
      });
      onDone();
    } catch (e) {
      setErr((e as Error).message); // e.g. the server's 403 for a role that can't approve
    } finally {
      setBusy(false);
    }
  }

  if (approval.status === "failed") {
    return (
      <div className="space-y-2">
        <button disabled={busy} onClick={() => act("retry")}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50">
          Retry action
        </button>
        {err && <ErrorBox message={err} />}
      </div>
    );
  }
  if (approval.status !== "pending") return null;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <button disabled={busy} onClick={() => act("approve")}
          className="rounded-md bg-green-600 px-4 py-2 text-sm font-medium text-white hover:bg-green-700 disabled:opacity-50">
          {LABELS[approval.action] ?? "Approve"}
        </button>
        <button disabled={busy} onClick={() => setRejecting((v) => !v)}
          className="rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50">
          Reject
        </button>
      </div>
      {rejecting && (
        <div className="flex gap-2">
          <input value={reason} onChange={(e) => setReason(e.target.value)}
            placeholder="Reason for rejecting"
            className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm" />
          <button disabled={busy || !reason.trim()} onClick={() => act("reject")}
            className="rounded-md bg-red-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
            Confirm reject
          </button>
        </div>
      )}
      {err && <ErrorBox message={err} />}
    </div>
  );
}
