"use client";

import { useEffect, useState } from "react";
import AppShell from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function SalesDashboardPage() {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadingDemo, setLoadingDemo] = useState(false);

  function loadSummary() {
    apiFetch("/datasources/dashboard/summary")
      .then((res) => {
        setData(res);
        setError(null);
      })
      .catch((e) => setError(e.message));
  }

  useEffect(() => {
    loadSummary();
  }, []);

  async function handleLoadDemo() {
    setLoadingDemo(true);
    try {
      await apiFetch("/datasources/load-demo", { method: "POST" });
      loadSummary();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoadingDemo(false);
    }
  }

  const kpis = data?.kpis;
  const maxChannelRev = Math.max(1, ...(kpis?.by_channel?.map((c: any) => c.gross_revenue) || [1]));
  const maxDayRev = Math.max(1, ...(kpis?.daily_trend?.map((d: any) => d.revenue) || [1]));

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold">Sales Command Center</h1>
            <p className="text-sm text-slate-400">
              Unified profit, fees, returns, and AI insights across Amazon, Shopify, WooCommerce, and Offline POS — loads in &lt;200ms with zero live LLM calls.
            </p>
          </div>
          <button
            onClick={handleLoadDemo}
            disabled={loadingDemo}
            className="rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-4 py-2 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/25 disabled:opacity-50"
          >
            {loadingDemo ? "Loading Demo..." : "Load Demo Store"}
          </button>
        </div>

        {error && (
          <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-4 text-sm text-amber-200">
            Sign in on the <strong>Sign In / Register</strong> button to view your workspace sales data. ({error})
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {[
            { label: "Gross Revenue", value: kpis ? `${data.currency} ${kpis.gross_revenue.toLocaleString()}` : "—" },
            { label: "Estimated Net Profit", value: kpis ? `${data.currency} ${kpis.net_profit_est.toLocaleString()}` : "—" },
            { label: "Profit Margin", value: kpis ? `${kpis.profit_margin_pct}%` : "—" },
            { label: "Total Orders / Returns", value: kpis ? `${kpis.total_orders} (${kpis.return_rate_pct}%)` : "—" },
          ].map((card) => (
            <div key={card.label} className="rounded-xl border border-slate-800 bg-[#0f172a] p-4">
              <div className="text-xs text-slate-400">{card.label}</div>
              <div className="mt-1 text-2xl font-bold text-white">{card.value}</div>
            </div>
          ))}
        </div>

        {/* Pure-SVG Visual Charts (zero heavy chart bundle bloat) */}
        {kpis?.by_channel?.length > 0 && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
              <h2 className="font-semibold mb-4">Revenue vs Profit by Channel</h2>
              <div className="space-y-3">
                {kpis.by_channel.map((ch: any) => (
                  <div key={ch.channel} className="space-y-1 text-xs">
                    <div className="flex justify-between">
                      <span className="capitalize font-medium">{ch.channel}</span>
                      <span className="text-slate-400">{ch.gross_revenue.toLocaleString()} rev · <span className="text-emerald-400">{ch.margin_pct}% margin</span></span>
                    </div>
                    <div className="h-3 rounded bg-slate-800 overflow-hidden flex">
                      <div className="h-full bg-indigo-500/80" style={{ width: `${(ch.gross_revenue / maxChannelRev) * 100}%` }} />
                    </div>
                    <div className="h-2 rounded bg-slate-800 overflow-hidden flex">
                      <div className="h-full bg-emerald-400" style={{ width: `${Math.max(0, (ch.net_profit / maxChannelRev) * 100)}%` }} />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
              <h2 className="font-semibold mb-4">Daily Revenue Trend</h2>
              <div className="flex items-end gap-2 h-40">
                {kpis.daily_trend.map((d: any) => (
                  <div key={d.date} className="flex-1 flex flex-col items-center gap-1">
                    <div
                      className="w-full rounded-t bg-emerald-500/80 min-h-[4px]"
                      style={{ height: `${Math.max(6, (d.revenue / maxDayRev) * 120)}px` }}
                      title={`${d.date}: ${d.revenue}`}
                    />
                    <span className="text-[10px] text-slate-400">{d.date.slice(5)}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
            <h2 className="font-semibold mb-3">Top SKUs</h2>
            {kpis?.top_products?.length ? (
              <table className="w-full text-sm">
                <thead className="text-left text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2">Product</th>
                    <th>Units</th>
                    <th>Revenue</th>
                    <th>Profit</th>
                  </tr>
                </thead>
                <tbody>
                  {kpis.top_products.map((p: any) => (
                    <tr key={p.sku} className="border-b border-slate-800/50">
                      <td className="py-2 font-medium">{p.product_name}</td>
                      <td>{p.units}</td>
                      <td>{p.revenue.toLocaleString()}</td>
                      <td className={p.profit < 0 ? "text-rose-400 font-semibold" : "text-emerald-400"}>{p.profit.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-sm text-slate-400">Upload a CSV/Excel export or click Load Demo Store to populate unified analytics.</p>
            )}
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
            <h2 className="font-semibold mb-3">Automated Business Suggestions</h2>
            <div className="space-y-3">
              {data?.suggestions?.length ? (
                data.suggestions.map((s: any, idx: number) => (
                  <div
                    key={idx}
                    className={`rounded-lg border p-3 ${
                      s.severity === "critical"
                        ? "border-rose-500/40 bg-rose-500/10"
                        : s.severity === "warning"
                        ? "border-amber-500/40 bg-amber-500/10"
                        : "border-emerald-500/30 bg-emerald-500/10"
                    }`}
                  >
                    <div className="text-sm font-semibold text-white">{s.title}</div>
                    <div className="text-xs text-slate-300 mt-1">{s.summary}</div>
                  </div>
                ))
              ) : (
                <p className="text-sm text-slate-400">Margin alerts, high-return warnings, and unprofitable SKU insights will appear here automatically.</p>
              )}
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
