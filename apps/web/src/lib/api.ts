export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Session = { token: string; name: string; role: string };

export const SESSION_KEY = "ramp_session";

export function parseSession(raw: string | null): Session | null {
  try {
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

export function getSession(): Session | null {
  if (typeof window === "undefined") return null;
  return parseSession(localStorage.getItem(SESSION_KEY));
}

export function setSession(s: Session | null) {
  if (s) localStorage.setItem(SESSION_KEY, JSON.stringify(s));
  else localStorage.removeItem(SESSION_KEY);
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function errorMessage(res: Response, fallback: string): Promise<string> {
  try {
    const j = await res.json();
    return typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
  } catch {
    return fallback;
  }
}

export async function login(username: string, password: string): Promise<Session> {
  const res = await fetch(`${API}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res, "Login failed"));
  const j = await res.json();
  return { token: j.access_token, name: j.name, role: j.role };
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const session = getSession();
  const res = await fetch(`${API}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(session ? { Authorization: `Bearer ${session.token}` } : {}),
      ...(init.headers ?? {}),
    },
    cache: "no-store",
  });
  if (res.status === 401) {
    setSession(null);
    if (typeof window !== "undefined" && window.location.pathname !== "/login") {
      // api() runs outside React, so there is no router; a full load also drops stale state.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.href = "/login";
    }
  }
  if (!res.ok) throw new ApiError(res.status, await errorMessage(res, res.statusText));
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
