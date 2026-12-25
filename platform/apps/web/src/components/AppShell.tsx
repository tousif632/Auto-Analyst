"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { BarChart3, Database, FileSpreadsheet, BookLock, MessageSquareLock, Settings, ShieldCheck, Sparkles, LogIn } from "lucide-react";
import { apiFetch, getAuthSession } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Sales Command Center", icon: BarChart3 },
  { href: "/data-sources", label: "Data Sources", icon: Database },
  { href: "/data-studio", label: "Data Studio", icon: FileSpreadsheet },
  { href: "/rag", label: "RAG Knowledge", icon: BookLock },
  { href: "/ask-ai", label: "Zero-Trust Ask AI", icon: MessageSquareLock },
  { href: "/settings", label: "Settings & Billing", icon: Settings },
];

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [automlStatus, setAutomlStatus] = useState<string | null>(null);
  const session = getAuthSession();

  async function handleLaunchAutoML() {
    setAutomlStatus("Queueing isolated worker...");
    try {
      const res = await apiFetch("/automl/jobs", {
        method: "POST",
        body: JSON.stringify({ target_column: "net_profit_est", task_type: "regression" }),
      });
      setAutomlStatus(`Queued (${res.id.slice(0, 8)})`);
    } catch (e: any) {
      setAutomlStatus(e.message || "Sign in to launch AutoML");
    }
  }

  return (
    <div className="flex min-h-screen bg-[#0b1120] text-slate-100">
      <aside className="w-64 border-r border-slate-800 bg-[#0f172a] p-4 flex flex-col justify-between">
        <div>
          <div className="flex items-center gap-2 px-2 py-3 mb-6">
            <ShieldCheck className="h-7 w-7 text-emerald-400" />
            <div>
              <div className="font-bold text-lg leading-tight">Auto Analyst</div>
              <div className="text-[11px] text-emerald-400">Zero-Trust Business BI</div>
            </div>
          </div>

          <nav className="space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                    active ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30" : "text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="space-y-3 border-t border-slate-800 pt-4">
          <div className="rounded-lg bg-slate-900 p-3 text-xs text-slate-400">
            <div className="font-semibold text-slate-200 mb-1">Privacy Guarantee</div>
            LLM never touches your database or raw rows.
          </div>
          <Link
            href="/login"
            className="flex items-center justify-center gap-2 rounded-lg border border-slate-700 py-2 text-sm hover:bg-slate-800"
          >
            <LogIn className="h-4 w-4" />
            {session.user ? session.user.full_name : "Sign In / Register"}
          </Link>
        </div>
      </aside>

      <main className="flex-1 flex flex-col">
        <header className="flex items-center justify-between border-b border-slate-800 bg-[#0f172a]/70 px-6 py-3 backdrop-blur">
          <div className="flex items-center gap-2 text-xs text-slate-300">
            <span className="inline-block h-2 w-2 rounded-full bg-emerald-400" />
            Privacy Mode: <span className="font-semibold text-emerald-300 uppercase">{session.workspace?.privacy_mode || "aggregate_only"}</span>
          </div>

          {/* Single Isolated AutoML Studio Button (keeps heavy ML out of core workflow) */}
          <div className="flex items-center gap-3">
            {automlStatus && <span className="text-xs text-slate-400">{automlStatus}</span>}
            <button
              onClick={handleLaunchAutoML}
              className="flex items-center gap-2 rounded-lg border border-indigo-500/40 bg-indigo-500/15 px-3 py-1.5 text-xs font-semibold text-indigo-300 hover:bg-indigo-500/25 transition"
            >
              <Sparkles className="h-3.5 w-3.5" />
              AutoML Studio
            </button>
          </div>
        </header>

        <div className="p-6 max-w-6xl w-full mx-auto">{children}</div>
      </main>
    </div>
  );
}
