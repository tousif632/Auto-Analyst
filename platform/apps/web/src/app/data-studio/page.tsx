"use client";

import { useState } from "react";
import AppShell from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function DataStudioPage() {
  const [file, setFile] = useState<File | null>(null);
  const [profile, setProfile] = useState<any>(null);
  const [dropPii, setDropPii] = useState(true);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  async function handleProfile() {
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await apiFetch("/data-studio/profile", { method: "POST", body: fd });
      setProfile(res);
      setStatusMsg("Profiled deterministically — zero data sent to any LLM.");
    } catch (e: any) {
      setStatusMsg(`Error: ${e.message}`);
    }
  }

  async function handleCleanDownload() {
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    fd.append("drop_duplicates", "true");
    fd.append("missing_strategy", "fill_median_mode");
    fd.append("drop_pii_columns", String(dropPii));
    try {
      const { token } = await import("@/lib/api").then((m) => m.getAuthSession());
      const base = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/v1";
      const res = await fetch(`${base}/data-studio/clean`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: fd,
        credentials: "include",
      });
      if (!res.ok) throw new Error("Clean failed");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "cleaned_dataset.csv";
      a.click();
      URL.revokeObjectURL(url);
      setStatusMsg(`Downloaded cleaned_dataset.csv (${res.headers.get("X-Cleaned-Rows")} rows, PII stripped=${dropPii}).`);
    } catch (e: any) {
      setStatusMsg(`Error: ${e.message}`);
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold">Data Studio (Clean & Profile)</h1>
          <p className="text-sm text-slate-400">
            Detect missing values, duplicates, and sensitive PII columns before loading data into analytics or AutoML.
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5 space-y-4">
          <input type="file" accept=".csv" onChange={(e) => setFile(e.target.files?.[0] || null)} className="text-sm text-slate-300" />
          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input type="checkbox" checked={dropPii} onChange={(e) => setDropPii(e.target.checked)} />
            Auto-drop PII / secret columns (email, phone, PAN, Aadhaar, password_hash)
          </label>
          <div className="flex flex-wrap gap-3">
            <button onClick={handleProfile} disabled={!file} className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50">
              Inspect &amp; Profile CSV
            </button>
            <button onClick={handleCleanDownload} disabled={!file} className="rounded-lg border border-indigo-500/40 bg-indigo-500/15 px-4 py-2 text-sm font-semibold text-indigo-300 hover:bg-indigo-500/25 disabled:opacity-50">
              Clean &amp; Download CSV
            </button>
          </div>
          {statusMsg && <div className="text-xs text-emerald-300">{statusMsg}</div>}
        </div>

        {profile && (
          <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5 space-y-4">
            <div className="flex gap-4 text-sm">
              <span>Rows: <strong>{profile.rows}</strong></span>
              <span>Columns: <strong>{profile.columns_count}</strong></span>
              <span>Duplicates: <strong className="text-amber-300">{profile.duplicate_rows}</strong></span>
              <span className="text-emerald-400">LLM Exposed: <strong>false</strong></span>
            </div>
            <table className="w-full text-sm">
              <thead className="text-left text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2">Column</th>
                  <th>Type</th>
                  <th>Missing</th>
                  <th>Unique</th>
                  <th>PII Classification</th>
                </tr>
              </thead>
              <tbody>
                {profile.columns.map((c: any) => (
                  <tr key={c.name} className="border-b border-slate-800/50">
                    <td className="py-2 font-medium">{c.name}</td>
                    <td>{c.dtype}</td>
                    <td>{c.missing_count} ({c.missing_pct}%)</td>
                    <td>{c.unique_count}</td>
                    <td className={c.pii_tag === "NONE" ? "text-slate-400" : "text-rose-400 font-semibold"}>{c.pii_tag}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AppShell>
  );
}
