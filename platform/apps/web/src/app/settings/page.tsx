"use client";

import { useEffect, useState } from "react";
import AppShell from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function SettingsPage() {
  const [billing, setBilling] = useState<any>(null);
  const [audit, setAudit] = useState<any[]>([]);
  const [team, setTeam] = useState<any[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("analyst");
  const [llmMode, setLlmMode] = useState("builtin");
  const [apiKey, setApiKey] = useState("");
  const [provider, setProvider] = useState("google");
  const [privacyMode, setPrivacyMode] = useState("aggregate_only");
  const [mfaSecret, setMfaSecret] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    apiFetch("/billing/overview").then(setBilling).catch(() => {});
    apiFetch("/workspace/audit-logs?limit=15").then((r) => setAudit(r.logs || [])).catch(() => {});
    apiFetch("/workspace/team").then((r) => setTeam(r.members || [])).catch(() => {});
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

  async function startCheckout(body: Record<string, any>) {
    try {
      const res = await apiFetch("/billing/checkout", { method: "POST", body: JSON.stringify(body) });
      setMsg(`Checkout order created on ${res.gateway.toUpperCase()}: ${res.gateway_order_id} (${res.currency} ${(res.amount_minor / 100).toLocaleString()}).`);
    } catch (err: any) {
      setMsg(err.message);
    }
  }

  async function handleInvite(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiFetch("/workspace/team/invite", { method: "POST", body: JSON.stringify({ email: inviteEmail, role: inviteRole }) });
      setInviteEmail("");
      const updated = await apiFetch("/workspace/team");
      setTeam(updated.members || []);
      setMsg("Team member invited.");
    } catch (err: any) {
      setMsg(err.message);
    }
  }

  async function enrollMFA() {
    try {
      const res = await apiFetch("/auth/mfa/enroll", { method: "POST" });
      setMfaSecret(res.secret);
      setMsg("Scan or enter the TOTP secret in Google Authenticator / Authy, then verify below.");
    } catch (err: any) {
      setMsg(err.message);
    }
  }

  async function verifyMFA() {
    try {
      await apiFetch("/auth/mfa/verify", { method: "POST", body: JSON.stringify({ code: mfaCode }) });
      setMfaSecret(null);
      setMfaCode("");
      setMsg("2FA (TOTP) enabled on your account!");
    } catch (err: any) {
      setMsg(err.message);
    }
  }

  async function eraseData() {
    if (!confirm("Permanently wipe ALL uploaded sales, RAG documents, schemas, and connections for this workspace?")) return;
    try {
      const res = await apiFetch("/workspace/data", { method: "DELETE" });
      setMsg(`Workspace wiped cleanly (OLAP=${res.olap_wiped}, RAG chunks=${res.rag_chunks_removed}).`);
    } catch (err: any) {
      setMsg(err.message);
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <h1 className="text-2xl font-bold">Settings, Security, BYO-LLM &amp; Billing</h1>

        {msg && <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200">{msg}</div>}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
            <div className="text-xs text-slate-400">Software License</div>
            <div className="text-xl font-bold capitalize mt-1">{billing?.license?.plan_tier || "Sign in to view"}</div>
            <div className="text-xs text-slate-400 mt-1">Seats: {billing?.license?.max_seats ?? "—"} | Connections: {billing?.license?.max_connections ?? "—"}</div>
            <div className="mt-3 flex flex-wrap gap-2">
              <button onClick={() => startCheckout({ gateway: "razorpay", purpose: "license", plan_tier: "starter", currency: "INR" })} className="rounded bg-slate-800 px-2.5 py-1 text-xs hover:bg-slate-700">Starter ₹9,999</button>
              <button onClick={() => startCheckout({ gateway: "razorpay", purpose: "license", plan_tier: "pro", currency: "INR" })} className="rounded bg-emerald-500/20 px-2.5 py-1 text-xs text-emerald-300 hover:bg-emerald-500/30">Pro ₹29,999</button>
              <button onClick={() => startCheckout({ gateway: "stripe", purpose: "license", plan_tier: "pro", currency: "USD" })} className="rounded bg-indigo-500/20 px-2.5 py-1 text-xs text-indigo-300 hover:bg-indigo-500/30">Pro $399 (Stripe)</button>
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
            <div className="text-xs text-slate-400">Built-in AI Credit Wallet</div>
            <div className="text-xl font-bold text-emerald-400 mt-1">
              {billing?.wallet ? `$${(billing.wallet.available_micro_usd / 1_000_000).toFixed(4)}` : "—"}
            </div>
            <div className="text-xs text-slate-400 mt-1">Exact integer micro-USD ledger (Reserve → Settle / Refund)</div>
            <div className="mt-3 flex flex-wrap gap-2">
              <button onClick={() => startCheckout({ gateway: "razorpay", purpose: "token_topup", credit_pack_id: "pack_inr_500", currency: "INR" })} className="rounded bg-slate-800 px-2.5 py-1 text-xs hover:bg-slate-700">+ ₹500</button>
              <button onClick={() => startCheckout({ gateway: "razorpay", purpose: "token_topup", credit_pack_id: "pack_inr_2000", currency: "INR" })} className="rounded bg-slate-800 px-2.5 py-1 text-xs hover:bg-slate-700">+ ₹2,000</button>
              <button onClick={() => startCheckout({ gateway: "stripe", purpose: "token_topup", credit_pack_id: "pack_usd_10", currency: "USD" })} className="rounded bg-indigo-500/20 px-2.5 py-1 text-xs text-indigo-300">+ $10</button>
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5 space-y-3">
          <h2 className="font-semibold">Workspace Default Privacy Mode &amp; 2FA</h2>
          <div className="flex flex-wrap gap-2 items-center">
            {[
              { id: "blind", label: "Blind Mode (0 values to LLM)" },
              { id: "aggregate_only", label: "Aggregate-Only (KPIs only)" },
              { id: "local_airgapped", label: "Local Air-Gapped (Ollama)" },
            ].map((m) => (
              <button key={m.id} onClick={() => updatePrivacy(m.id)} className={`rounded-lg px-3 py-2 text-xs font-semibold border ${privacyMode === m.id ? "border-emerald-400 bg-emerald-500/20 text-emerald-300" : "border-slate-700 bg-slate-900 text-slate-300"}`}>
                {m.label}
              </button>
            ))}
            <button onClick={enrollMFA} className="ml-auto rounded-lg border border-indigo-500/40 bg-indigo-500/15 px-3 py-2 text-xs font-semibold text-indigo-300">
              Enable 2FA (TOTP)
            </button>
          </div>
          {mfaSecret && (
            <div className="flex flex-wrap items-center gap-3 pt-2 text-xs">
              <span className="font-mono bg-slate-900 px-2 py-1 rounded">Secret: {mfaSecret}</span>
              <input className="rounded border border-slate-700 bg-slate-900 px-2 py-1 w-28" placeholder="6-digit code" value={mfaCode} onChange={(e) => setMfaCode(e.target.value)} />
              <button onClick={verifyMFA} className="rounded bg-emerald-500 px-3 py-1 font-semibold text-slate-950">Verify</button>
            </div>
          )}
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
        </form>

        <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5 space-y-3">
          <h2 className="font-semibold">Team &amp; RBAC</h2>
          <form onSubmit={handleInvite} className="flex flex-wrap gap-2">
            <input className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" type="email" placeholder="teammate@company.com" value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} required />
            <select className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" value={inviteRole} onChange={(e) => setInviteRole(e.target.value)}>
              <option value="analyst">Analyst</option>
              <option value="admin">Admin</option>
              <option value="viewer">Viewer</option>
              <option value="billing">Billing</option>
            </select>
            <button type="submit" className="rounded-lg bg-slate-800 px-4 py-2 text-sm hover:bg-slate-700">Invite</button>
          </form>
          <div className="space-y-1 text-xs text-slate-300">
            {team.map((m, i) => (
              <div key={i} className="flex justify-between border-b border-slate-800/60 py-1.5">
                <span>{m.email}</span>
                <span className="capitalize text-slate-400">{m.role} · {m.status}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
          <div className="flex justify-between items-center mb-3">
            <h2 className="font-semibold">Immutable Audit Log (Zero Raw Data / Zero Secrets)</h2>
            <button onClick={eraseData} className="rounded border border-rose-500/40 bg-rose-500/10 px-3 py-1 text-xs text-rose-300 hover:bg-rose-500/20">
              Delete Workspace Data (DPDP/GDPR)
            </button>
          </div>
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
