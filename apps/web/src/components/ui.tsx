const COLORS: Record<string, string> = {
  open: "bg-slate-100 text-slate-700",
  investigating: "bg-blue-100 text-blue-800",
  awaiting_approval: "bg-amber-100 text-amber-800",
  escalated: "bg-orange-100 text-orange-800",
  resolved: "bg-green-100 text-green-800",
  pending: "bg-amber-100 text-amber-800",
  approved: "bg-blue-100 text-blue-800",
  executed: "bg-green-100 text-green-800",
  rejected: "bg-slate-200 text-slate-700",
  failed: "bg-red-100 text-red-800",
  superseded: "bg-slate-100 text-slate-500",
  unlock_account: "bg-blue-100 text-blue-800",
  escalate_to_human: "bg-orange-100 text-orange-800",
  reply_with_guidance: "bg-green-100 text-green-800",
  active: "bg-green-100 text-green-800",
  locked: "bg-amber-100 text-amber-800",
  suspended: "bg-red-100 text-red-800",
};

export function Badge({ value }: { value: string }) {
  return (
    <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-medium ${COLORS[value] ?? "bg-slate-100 text-slate-700"}`}>
      {value.replaceAll("_", " ")}
    </span>
  );
}

export function Card({ title, children, className = "" }:
  { title?: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={`rounded-lg border border-slate-200 bg-white p-5 shadow-sm ${className}`}>
      {title && <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">{title}</h2>}
      {children}
    </section>
  );
}

export function ErrorBox({ message }: { message: string }) {
  return <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">{message}</div>;
}

export function Loading() {
  return <p className="text-sm text-slate-500">Loading…</p>;
}
