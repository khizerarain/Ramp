import type { Metadata } from "next";
import { Suspense } from "react";
import "./globals.css";
import { Nav } from "@/components/Nav";

export const metadata: Metadata = {
  title: "Ramp",
  description: "AI investigations with guardrails",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-slate-50 text-slate-900 antialiased">
        <div className="flex min-h-screen">
          <Suspense fallback={<aside className="w-56 shrink-0 border-r border-slate-200 bg-white" />}>
            <Nav />
          </Suspense>
          <main className="max-w-6xl flex-1 p-8">{children}</main>
        </div>
      </body>
    </html>
  );
}
