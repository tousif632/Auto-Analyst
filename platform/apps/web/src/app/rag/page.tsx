"use client";

import { useState } from "react";
import AppShell from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function RAGKnowledgePage() {
  const [sourceName, setSourceName] = useState("return_policy.txt");
  const [content, setContent] = useState("");
  const [ingestMsg, setIngestMsg] = useState<string | null>(null);
  const [query, setQuery] = useState("return window");
  const [hits, setHits] = useState<any[]>([]);

  async function handleIngest(e: React.FormEvent) {
    e.preventDefault();
    try {
      const res = await apiFetch("/ai/rag/ingest", {
        method: "POST",
        body: JSON.stringify({ source_name: sourceName, source_type: "policy_doc", content }),
      });
      setIngestMsg(`Indexed ${res.chunks_indexed} chunk(s). Automatically redacted ${res.pii_entities_redacted} PII item(s) before storage.`);
      setContent("");
    } catch (err: any) {
      setIngestMsg(`Error: ${err.message}`);
    }
  }

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    try {
      const res = await apiFetch("/ai/rag/search", { method: "POST", body: JSON.stringify({ query, top_k: 5 }) });
      setHits(res.hits || []);
    } catch {
      setHits([]);
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold">Tenant-Isolated RAG Knowledge Base</h1>
          <p className="text-sm text-slate-400">Upload store policies, product catalogs, or SOPs. Emails, phones, PAN, Aadhaar, and cards are redacted BEFORE indexing.</p>
        </div>

        <form onSubmit={handleIngest} className="rounded-xl border border-slate-800 bg-[#0f172a] p-5 space-y-3">
          <input className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" placeholder="Document name" value={sourceName} onChange={(e) => setSourceName(e.target.value)} required />
          <textarea className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm h-28" placeholder="Paste policy text, SOP, or catalog notes..." value={content} onChange={(e) => setContent(e.target.value)} required />
          <button type="submit" className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400">
            Redact PII & Index Document
          </button>
          {ingestMsg && <div className="text-xs text-emerald-300">{ingestMsg}</div>}
        </form>

        <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5 space-y-3">
          <form onSubmit={handleSearch} className="flex gap-3">
            <input className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search tenant-isolated knowledge..." />
            <button type="submit" className="rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-4 py-2 text-sm text-emerald-300">Search</button>
          </form>
          <div className="space-y-2">
            {hits.map((h) => (
              <div key={h.id} className="rounded-lg border border-slate-700 bg-slate-900 p-3 text-xs">
                <div className="font-semibold text-emerald-300 mb-1">{h.source_name} (score: {h.score})</div>
                <div className="text-slate-300">{h.content_redacted}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
