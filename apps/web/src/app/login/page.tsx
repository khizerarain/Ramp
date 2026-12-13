"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { login, setSession } from "@/lib/api";
import { Card, ErrorBox } from "@/components/ui";

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      setSession(await login(username, password));
      router.replace("/");
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto mt-24 w-full max-w-sm space-y-4">
      <div className="text-center">
        <div className="text-2xl font-bold">Ramp</div>
        <div className="text-sm text-slate-500">AI investigations with guardrails</div>
      </div>
      <Card>
        <form onSubmit={submit} className="space-y-3">
          <input value={username} onChange={(e) => setUsername(e.target.value)}
            placeholder="Username" autoComplete="username"
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" />
          <input value={password} onChange={(e) => setPassword(e.target.value)}
            type="password" placeholder="Password" autoComplete="current-password"
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" />
          <button disabled={busy || !username || !password}
            className="w-full rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">
            {busy ? "Signing in…" : "Sign in"}
          </button>
          {err && <ErrorBox message={err} />}
        </form>
      </Card>
    </div>
  );
}
