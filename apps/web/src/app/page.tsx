"use client";
import Link from "next/link";
import { Approval, AuditRow, Ticket, fmt } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Card, ErrorBox, Loading } from "@/components/ui";

export default function Overview() {
  const t = useApi<Ticket[]>("/api/tickets");
  const a = useApi<Approval[]>("/api/approvals?status=pending");
  const l = useApi<AuditRow[]>("/api/audit");

  if (t.loading || a.loading || l.loading) return <Loading />;
  const err = t.error || a.error || l.error;
  if (err) return <ErrorBox message={`Could not reach the API: ${err}`} />;

  const tickets = t.data ?? [];
  const count = (s: string) => tickets.filter((x) => x.status === s).length;
  const stats = [
    { label: "Open tickets", value: count("open"), href: "/tickets" },
    { label: "Awaiting approval", value: a.data?.length ?? 0, href: "/approvals" },
    { label: "Escalated", value: count("escalated"), href: "/tickets" },
    { label: "Resolved", value: count("resolved"), href: "/tickets" },
  ];

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Overview</h1>
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {stats.map((s) => (
          <Link key={s.label} href={s.href}>
            <Card className="hover:border-slate-400">
              <div className="text-3xl font-bold">{s.value}</div>
              <div className="text-sm text-slate-500">{s.label}</div>
            </Card>
          </Link>
        ))}
      </div>
      <Card title="Recent activity">
        <ul className="divide-y divide-slate-100 text-sm">
          {(l.data ?? []).slice(0, 8).map((r) => (
            <li key={r.id} className="flex justify-between py-2">
              <span><b>{r.actor}</b> · {r.event.replaceAll("_", " ")} · {r.entity} #{r.entity_id}</span>
              <span className="text-slate-500">{fmt(r.at)}</span>
            </li>
          ))}
          {(l.data ?? []).length === 0 && <li className="py-2 text-slate-500">No activity yet. Investigate a ticket.</li>}
        </ul>
      </Card>
    </div>
  );
}
