"use client";

import { useState } from "react";
import AppShell from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function AskAIPage() {
  const [question, setQuestion] = useState("Why is my profit margin different across channels?");
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleAsk(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch("/ai/ask", {
        method: "POST",
        body: JSON.stringify({ question }),
      });
      setResult(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold">Zero-Trust Ask AI</h1>
          <p className="text-sm text-slate-400">Every query passes the AST Firewall and Privacy Policy before touching data. Raw rows never reach an external LLM.</p>
        </div>

        <form onSubmit={handleAsk} className="flex gap-3">
          <input
            className="flex-1 rounded-lg border border-slate-700 bg-[#0f172a] px-4 py-3 text-sm"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about sales, margins, returns, or product velocity..."
          />
          <button disabled={loading} type="submit" className="rounded-lg bg-emerald-500 px-6 py-3 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50">
            {loading ? "Checking..." : "Ask Safely"}
          </button>
        </form>

        {error && <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-300">{error}</div>}

        {result && (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2 text-xs">
              <span className="rounded-full bg-emerald-500/15 px-3 py-1 text-emerald-300">Mode: {result.privacy_mode}</span>
              <span className="rounded-full bg-slate-800 px-3 py-1 text-slate-300">LLM Saw Raw Rows: {String(result.llm_saw_raw_rows)}</span>
              <span className="rounded-full bg-slate-800 px-3 py-1 text-slate-300">PII Redacted: {result.pii_items_redacted}</span>
              <span className="rounded-full bg-slate-800 px-3 py-1 text-slate-300">Tokens: {result.tokens_used}</span>
              <span className="rounded-full bg-slate-800 px-3 py-1 text-slate-300">{result.duration_ms}ms</span>
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5 whitespace-pre-line text-sm leading-relaxed">
              {result.answer}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
