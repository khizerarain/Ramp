export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const USERS: Record<string, string> = { maria: "agent", james: "supervisor" };

export function getUser(): string {
  if (typeof window === "undefined") return "maria";
  return localStorage.getItem("ramp_user") ?? "maria";
}

export function setUser(name: string) {
  localStorage.setItem("ramp_user", name);
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", "X-User": getUser(), ...(init.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {}
    throw new ApiError(res.status, msg);
  }
  return res.json();
}

export function fmt(ts: string): string {
  const s = /Z|[+-]\d\d:\d\d$/.test(ts) ? ts : ts + "Z"; // SQLite drops the timezone
  return new Date(s).toLocaleString();
}

export type Ticket = {
  id: number; subject: string; status: string; category: string | null;
  sender_email: string; customer_id: number; customer_name: string; created_at: string;
};

export type Approval = {
  id: number; status: string; action: string; ticket_id: number; ticket_subject: string;
  confidence: number; summary: string | null; ai_proposed_action: string | null;
  policy_overrides: string[]; decided_by: string | null;
  result: Record<string, unknown> | null; reject_reason: string | null;
};

export type Report = {
  category?: string; summary?: string; findings?: string[];
  evidence?: { source: string; detail: string }[];
  confidence?: number; recommended_action?: string; reasoning?: string;
  ai_proposed_action?: string; policy_overrides?: string[];
  trace?: { step: number; tool: string; args: unknown; result: unknown }[];
};

export type TicketDetail = {
  id: number; subject: string; body: string; status: string;
  category: string | null; sender_email: string;
  customer: { id: number; name: string; email: string; account_status: string; lock_reason: string | null };
  investigation: {
    id: number; confidence: number; recommended_action: string | null;
    report: Report; created_at: string;
  } | null;
  approval: Approval | null;
};

export type AuditRow = {
  id: number; actor: string; event: string; entity: string;
  entity_id: number | null; details: Record<string, unknown>; at: string;
};
