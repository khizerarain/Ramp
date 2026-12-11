"use client";
import Link from "next/link";
import { useState } from "react";
import { Approval } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { ApprovalActions } from "@/components/ApprovalActions";
import { Badge, Card, ErrorBox, Loading } from "@/components/ui";

export default function ApprovalsPage() {
  const [filter, setFilter] = useState<"pending" | "all">("pending");
  const { data, error, loading, reload } = useApi<Approval[]>(
    filter === "pending" ? "/api/approvals?status=pending" : "/api/approvals"
  );

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Approvals</h1>
      <div className="flex gap-2">
        {(["pending", "all"] as const).map((f) => (
          <button key={f} onClick={() => setFilter(f)}
            className={`rounded-full px-3 py-1 text-sm ${filter === f ? "bg-slate-900 text-white" : "bg-white ring-1 ring-slate-300"}`}>
            {f}
          </button>
        ))}
      </div>
      {loading && <Loading />}
      {error && <ErrorBox message={error} />}
      {(data ?? []).map((a) => (
        <Card key={a.id}>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <Link href={`/tickets/${a.ticket_id}`} className="font-medium text-blue-700 hover:underline">
              #{a.ticket_id} {a.ticket_subject}
            </Link>
            <Badge value={a.action} /> <Badge value={a.status} />
            <span className="text-xs text-slate-500">confidence {Math.round(a.confidence * 100)}%</span>
          </div>
          {a.summary && <p className="mb-2 text-sm text-slate-700">{a.summary}</p>}
          {a.policy_overrides.length > 0 && (
            <p className="mb-2 text-xs text-amber-800">Policy changed the AI’s proposal: {a.policy_overrides.join("; ")}</p>
          )}
          <ApprovalActions approval={a} onDone={reload} />
        </Card>
      ))}
      {!loading && (data ?? []).length === 0 && <p className="text-sm text-slate-500">Nothing here.</p>}
    </div>
  );
}
