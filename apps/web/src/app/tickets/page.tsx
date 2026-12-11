"use client";
import Link from "next/link";
import { useState } from "react";
import { Ticket, fmt } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Badge, Card, ErrorBox, Loading } from "@/components/ui";

const FILTERS = ["open", "awaiting_approval", "escalated", "resolved", "all"];

export default function TicketsPage() {
  const { data, error, loading } = useApi<Ticket[]>("/api/tickets");
  const [filter, setFilter] = useState("open");

  if (loading) return <Loading />;
  if (error) return <ErrorBox message={error} />;

  const rows = (data ?? []).filter((t) => filter === "all" || t.status === filter);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Tickets</h1>
      <div className="flex gap-2">
        {FILTERS.map((f) => (
          <button key={f} onClick={() => setFilter(f)}
            className={`rounded-full px-3 py-1 text-sm ${filter === f ? "bg-slate-900 text-white" : "bg-white text-slate-700 ring-1 ring-slate-300"}`}>
            {f.replaceAll("_", " ")}
          </button>
        ))}
      </div>
      <Card className="p-0">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr><th className="p-3">#</th><th className="p-3">Subject</th><th className="p-3">Customer</th>
              <th className="p-3">Status</th><th className="p-3">Created</th></tr>
          </thead>
          <tbody>
            {rows.map((t) => (
              <tr key={t.id} className="border-b border-slate-100 hover:bg-slate-50">
                <td className="p-3">{t.id}</td>
                <td className="p-3"><Link className="font-medium text-blue-700 hover:underline" href={`/tickets/${t.id}`}>{t.subject}</Link></td>
                <td className="p-3">{t.customer_name}</td>
                <td className="p-3"><Badge value={t.status} /></td>
                <td className="p-3 text-slate-500">{fmt(t.created_at)}</td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={5} className="p-6 text-center text-slate-500">No tickets in this view.</td></tr>}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
