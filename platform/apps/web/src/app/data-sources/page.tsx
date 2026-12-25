"use client";

import { useState } from "react";
import AppShell from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function DataSourcesPage() {
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);
  const [dbMsg, setDbMsg] = useState<string | null>(null);
  const [ecomMsg, setEcomMsg] = useState<string | null>(null);
  const [ecomForm, setEcomForm] = useState({
    platform: "shopify",
    name: "My Shopify Store",
    store_domain_or_region: "",
    api_key_or_client_id: "",
    api_secret_or_token: "",
    webhook_secret: "",
  });
  const [dbForm, setDbForm] = useState({
    name: "Production Read-Only DB",
    db_type: "supabase",
    host: "",
    port: 5432,
    user: "",
    password: "",
    database: "postgres",
    privacy_mode: "blind",
  });

  async function handleCSV(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    setUploadMsg("Uploading & pseudonymizing customer identifiers...");
    try {
      const res = await apiFetch("/datasources/upload-csv", { method: "POST", body: fd });
      setUploadMsg(`Detected "${res.detected_template}" — ingested ${res.rows_ingested} orders cleanly (zero raw PII stored).`);
    } catch (err: any) {
      setUploadMsg(`Error: ${err.message}`);
    }
  }

  async function handleConnectEcom(e: React.FormEvent) {
    e.preventDefault();
    try {
      const res = await apiFetch("/connectors", { method: "POST", body: JSON.stringify(ecomForm) });
      setEcomMsg(`Connected ${res.connector_type} (${res.name}) — API secrets envelope-encrypted!`);
    } catch (err: any) {
      setEcomMsg(`Error: ${err.message}`);
    }
  }

  async function handleConnectDB(e: React.FormEvent) {
    e.preventDefault();
    setDbMsg("Testing read-only privileges & encrypting credentials...");
    try {
      const res = await apiFetch("/datasources/sql/connect", { method: "POST", body: JSON.stringify(dbForm) });
      setDbMsg(`Connected! Read-only verified: ${res.read_only_verified ? "YES" : "WARNING"} | Tables indexed (schema only): ${res.tables_count}`);
    } catch (err: any) {
      setDbMsg(`Error: ${err.message}`);
    }
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <h1 className="text-2xl font-bold">Data Sources & Integrations</h1>

        <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5 space-y-3">
          <h2 className="font-semibold">Upload Sales CSV (Amazon, Shopify, WooCommerce, Offline POS/Tally)</h2>
          <p className="text-xs text-slate-400">Customer emails & phones are SHA-256 salted-hashed immediately on ingest before entering analytics.</p>
          <input type="file" accept=".csv,.xlsx,.xls" onChange={handleCSV} className="text-sm text-slate-300" />
          {uploadMsg && <div className="text-xs text-emerald-300">{uploadMsg}</div>}
        </div>

        <form onSubmit={handleConnectEcom} className="rounded-xl border border-slate-800 bg-[#0f172a] p-5 space-y-3">
          <h2 className="font-semibold">Connect Online Store / Marketplace (Shopify, Amazon SP-API, WooCommerce)</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <select className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" value={ecomForm.platform} onChange={(e) => setEcomForm({ ...ecomForm, platform: e.target.value })}>
              <option value="shopify">Shopify Admin API + Webhooks</option>
              <option value="amazon_spapi">Amazon Seller Central (SP-API)</option>
              <option value="woocommerce">WooCommerce REST v3</option>
            </select>
            <input className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" placeholder="Display Name" value={ecomForm.name} onChange={(e) => setEcomForm({ ...ecomForm, name: e.target.value })} required />
            <input className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" placeholder="Domain or Region (e.g. store.myshopify.com / eu)" value={ecomForm.store_domain_or_region} onChange={(e) => setEcomForm({ ...ecomForm, store_domain_or_region: e.target.value })} required />
            <input className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" placeholder="Client ID / Consumer Key" value={ecomForm.api_key_or_client_id} onChange={(e) => setEcomForm({ ...ecomForm, api_key_or_client_id: e.target.value })} required />
            <input className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" type="password" placeholder="Access Token / Refresh Token" value={ecomForm.api_secret_or_token} onChange={(e) => setEcomForm({ ...ecomForm, api_secret_or_token: e.target.value })} required />
            <input className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" type="password" placeholder="Webhook Secret (Optional)" value={ecomForm.webhook_secret} onChange={(e) => setEcomForm({ ...ecomForm, webhook_secret: e.target.value })} />
          </div>
          <button type="submit" className="rounded-lg bg-indigo-500 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-400">
            Encrypt & Connect Store
          </button>
          {ecomMsg && <div className="text-xs text-emerald-300">{ecomMsg}</div>}
        </form>

        <form onSubmit={handleConnectDB} className="rounded-xl border border-slate-800 bg-[#0f172a] p-5 space-y-3">
          <h2 className="font-semibold">Connect Read-Only Database (Tech Companies)</h2>
          <p className="text-xs text-slate-400">Credentials are AES-256-GCM envelope-encrypted. The LLM only ever sees table/column names — zero credentials, zero rows.</p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <select className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" value={dbForm.db_type} onChange={(e) => setDbForm({ ...dbForm, db_type: e.target.value })}>
              <option value="supabase">Supabase Pooler</option>
              <option value="postgres">PostgreSQL</option>
              <option value="mysql">MySQL</option>
            </select>
            <input className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" placeholder="Host (e.g. aws-1-...pooler.supabase.com)" value={dbForm.host} onChange={(e) => setDbForm({ ...dbForm, host: e.target.value })} required />
            <input className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" placeholder="Read-Only Username" value={dbForm.user} onChange={(e) => setDbForm({ ...dbForm, user: e.target.value })} required />
            <input className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" type="password" placeholder="Password" value={dbForm.password} onChange={(e) => setDbForm({ ...dbForm, password: e.target.value })} required />
            <input className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" placeholder="Database Name" value={dbForm.database} onChange={(e) => setDbForm({ ...dbForm, database: e.target.value })} required />
            <select className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" value={dbForm.privacy_mode} onChange={(e) => setDbForm({ ...dbForm, privacy_mode: e.target.value })}>
              <option value="blind">Blind Mode (LLM sees 0 rows/values)</option>
              <option value="aggregate_only">Aggregate-Only Mode</option>
              <option value="local_airgapped">Local Air-Gapped (Ollama)</option>
            </select>
          </div>
          <button type="submit" className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400">
            Verify & Encrypt Connection
          </button>
          {dbMsg && <div className="text-xs text-slate-200">{dbMsg}</div>}
        </form>
      </div>
    </AppShell>
  );
}
