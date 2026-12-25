"use client";

import { useEffect, useState } from "react";
import AppShell from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function SettingsPage() {
  const [billing, setBilling] = useState<any>(null);
  const [audit, setAudit] = useState<any[]>([]);
  const [llmMode, setLlmMode] = useState("builtin");
  const [apiKey, setApiKey] = useState("");
  const [provider, setProvider] = useState("google");
  const [privacyMode, setPrivacyMode] = useState("aggregate_only");
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    apiFetch("/billing/overview").then(setBilling).catch(() => {});
    apiFetch("/workspace/audit-logs?limit=15").then((r) => setAudit(r.logs || [])).catch(() => {});
  }, []);

  async function saveLLM(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiFetch("/workspace/llm-config", {
        method: "PUT",
        body: JSON.stringify({ mode: llmMode, provider, model_name: provider === "google" ? "gemini-2.5-flash-lite" : "gpt-4o-mini", api_key: apiKey || undefined }),
      });
      setApiKey("");
      setMsg("Saved! BYO-LLM key is envelope-encrypted (AES-256-GCM) and never returned to the browser.");
    } catch (err: any) {
      setMsg(err.message);
    }
  }

  async function updatePrivacy(mode: string) {
    setPrivacyMode(mode);
    try {
      await apiFetch("/workspace/privacy-mode", { method: "PATCH", body: JSON.stringify({ privacy_mode: mode }) });
      setMsg(`Workspace privacy mode switched to ${mode.toUpperCase()}.`);
    } catch (err: any) {
      setMsg(err.message);
    }
  }

  async function startCheckout(planTier: string, gateway: "razorpay" | "stripe") {
    try {
      const currency = gateway === "razorpay" ? "INR" : "USD";
      const res = await apiFetch("/billing/checkout", {
        method: "POST",
        body: JSON.stringify({ gateway, purpose: "license", plan_tier: planTier, currency }),
      });
      setMsg(`Checkout order created on ${res.gateway.toUpperCase()}: ${res.gateway_order_id} (${res.currency} ${(res.amount_minor / 100).toLocaleString()}).`);
    } catch (err: any) {
      setMsg(err.message);
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <h1 className="text-2xl font-bold">Settings, Security, BYO-LLM & Billing</h1>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
            <div className="text-xs text-slate-400">Software License</div>
            <div className="text-xl font-bold capitalize mt-1">{billing?.license?.plan_tier || "Sign in to view"}</div>
            <div className="text-xs text-slate-400 mt-1">Seats: {billing?.license?.max_seats ?? "—"} | Connections: {billing?.license?.max_connections ?? "—"}</div>
            <div className="mt-3 flex flex-wrap gap-2">
              <button onClick={() => startCheckout("starter", "razorpay")} className="rounded bg-slate-800 px-2.5 py-1 text-xs hover:bg-slate-700">Buy Starter (Razorpay ₹9,999)</button>
              <button onClick={() => startCheckout("pro", "razorpay")} className="rounded bg-emerald-500/20 px-2.5 py-1 text-xs text-emerald-300 hover:bg-emerald-500/30">Buy Pro (Razorpay ₹29,999)</button>
              <button onClick={() => startCheckout("pro", "stripe")} className="rounded bg-indigo-500/20 px-2.5 py-1 text-xs text-indigo-300 hover:bg-indigo-500/30">Buy Pro (Stripe $399)</button>
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
            <div className="text-xs text-slate-400">Built-in AI Credit Wallet</div>
            <div className="text-xl font-bold text-emerald-400 mt-1">
              {billing?.wallet ? `$${(billing.wallet.available_micro_usd / 1_000_000).toFixed(4)}` : "—"}
            </div>
            <div className="text-xs text-slate-400 mt-1">Exact integer micro-USD ledger (atomic Reserve → Settle / Refund)</div>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5 space-y-3">
          <h2 className="font-semibold">Workspace Default Privacy Mode</h2>
          <div className="flex flex-wrap gap-2">
            {[
              { id: "blind", label: "Blind Mode (0 values to LLM)" },
              { id: "aggregate_only", label: "Aggregate-Only (KPIs only)" },
              { id: "local_airgapped", label: "Local Air-Gapped (Ollama)" },
            ].map((m) => (
              <button
                key={m.id}
                onClick={() => updatePrivacy(m.id)}
                className={`rounded-lg px-3 py-2 text-xs font-semibold border ${
                  privacyMode === m.id ? "border-emerald-400 bg-emerald-500/20 text-emerald-300" : "border-slate-700 bg-slate-900 text-slate-300"
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={saveLLM} className="rounded-xl border border-slate-800 bg-[#0f172a] p-5 space-y-3">
          <h2 className="font-semibold">AI Provider Mode (Built-in Metered vs BYO-LLM vs Air-Gapped Local)</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <select className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" value={llmMode} onChange={(e) => setLlmMode(e.target.value)}>
              <option value="builtin">Built-in Metered Credits</option>
              <option value="byo_key">BYO-LLM (Own API Key — 0 Charge)</option>
              <option value="local_ollama">Air-Gapped Local (Ollama)</option>
            </select>
            <select className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" value={provider} onChange={(e) => setProvider(e.target.value)}>
              <option value="google">Google Gemini</option>
              <option value="openai">OpenAI</option>
              <option value="anthropic">Anthropic</option>
              <option value="groq">Groq</option>
              <option value="ollama">Ollama (Local)</option>
            </select>
            {llmMode === "byo_key" && (
              <input className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" type="password" placeholder="Paste API Key (Encrypted)" value={apiKey} onChange={(e) => setApiKey(e.target.value)} required />
            )}
          </div>
          <button type="submit" className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400">
            Save AI Configuration
          </button>
          {msg && <div className="text-xs text-emerald-300">{msg}</div>}
        </form>

        <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
          <h2 className="font-semibold mb-3">Immutable Audit Log (Zero Raw Data / Zero Secrets)</h2>
          {audit.length ? (
            <div className="space-y-1 text-xs font-mono text-slate-300">
              {audit.map((a) => (
                <div key={a.id} className="flex justify-between border-b border-slate-800/60 py-1.5">
                  <span>{a.action}</span>
                  <span className="text-slate-400">mode={a.privacy_mode} | pii_blocked={String(a.pii_blocked)} | {a.duration_ms}ms</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-400">Sign in as Owner/Admin to view security audit logs.</p>
          )}
        </div>
      </div>
    </AppShell>
  );
}
