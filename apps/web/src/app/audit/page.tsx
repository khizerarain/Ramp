"use client";
import { useState } from "react";
import { AuditRow, fmt } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Card, ErrorBox, Loading } from "@/components/ui";

export default function AuditPage() {
  const { data, error, loading, reload } = useApi<AuditRow[]>("/api/audit");
  const [q, setQ] = useState("");

  if (loading) return <Loading />;
  if (error) return <ErrorBox message={error} />;

  const rows = (data ?? []).filter((r) =>
    `${r.actor} ${r.event} ${r.entity}`.toLowerCase().includes(q.toLowerCase()));

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Audit log</h1>
        <button onClick={() => void reload()} className="rounded-md border border-slate-300 px-3 py-1.5 text-sm">Refresh</button>
      </div>
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter by actor, event or entity"
        className="w-full max-w-sm rounded-md border border-slate-300 px-3 py-2 text-sm" />
      <Card className="overflow-x-auto p-0">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr><th className="p-3">Time</th><th className="p-3">Actor</th><th className="p-3">Event</th>
              <th className="p-3">Entity</th><th className="p-3">Details</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-b border-slate-100 align-top">
                <td className="whitespace-nowrap p-3 text-slate-500">{fmt(r.at)}</td>
                <td className="p-3">{r.actor}</td>
                <td className="p-3 font-medium">{r.event.replaceAll("_", " ")}</td>
                <td className="p-3">{r.entity} #{r.entity_id}</td>
                <td className="max-w-md p-3 font-mono text-xs text-slate-600">{JSON.stringify(r.details)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
