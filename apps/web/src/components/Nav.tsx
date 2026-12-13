"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useSyncExternalStore } from "react";
import { SESSION_KEY, parseSession, setSession } from "@/lib/api";

function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange);
  return () => window.removeEventListener("storage", onChange);
}

// The raw string is a stable snapshot; a parsed object would be new on every read.
const readRaw = () => localStorage.getItem(SESSION_KEY);

const LINKS = [
  { href: "/", label: "Overview" },
  { href: "/tickets", label: "Tickets" },
  { href: "/approvals", label: "Approvals" },
  { href: "/audit", label: "Audit log" },
];

export function Nav() {
  const path = usePathname();
  const router = useRouter();
  const raw = useSyncExternalStore(subscribe, readRaw, () => undefined);
  const session = parseSession(raw ?? null);

  useEffect(() => {
    if (raw === null && path !== "/login") router.replace("/login");
  }, [raw, path, router]);

  if (path === "/login") return null;

  function logout() {
    setSession(null);
    router.replace("/login");
  }

  return (
    <aside className="flex w-56 shrink-0 flex-col border-r border-slate-200 bg-white p-4">
      <div className="mb-6">
        <div className="text-xl font-bold">Ramp</div>
        <div className="text-xs text-slate-500">AI investigations with guardrails</div>
      </div>
      <nav className="flex flex-1 flex-col gap-1">
        {LINKS.map((l) => {
          const active = l.href === "/" ? path === "/" : path.startsWith(l.href);
          return (
            <Link key={l.href} href={l.href}
              className={`rounded-md px-3 py-2 text-sm ${active ? "bg-slate-900 text-white" : "text-slate-700 hover:bg-slate-100"}`}>
              {l.label}
            </Link>
          );
        })}
      </nav>
      <div className="mt-6 border-t border-slate-200 pt-4 text-sm">
        {session && <div className="mb-2 text-slate-600">{session.name} ({session.role})</div>}
        <button onClick={logout} className="w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm hover:bg-slate-50">
          Sign out
        </button>
      </div>
    </aside>
  );
}
