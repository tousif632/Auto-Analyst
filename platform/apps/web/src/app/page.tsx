"use client";

import { useEffect, useState } from "react";
import AppShell from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

export default function SalesDashboardPage() {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch("/datasources/dashboard/summary")
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  const kpis = data?.kpis;

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold">Sales Command Center</h1>
          <p className="text-sm text-slate-400">
            Unified profit, fees, returns, and AI insights across Amazon, Shopify, WooCommerce, and Offline POS — loads in &lt;200ms with zero live LLM calls.
          </p>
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

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
            <h2 className="font-semibold mb-3">Channel Breakdown</h2>
            {kpis?.by_channel?.length ? (
              <table className="w-full text-sm">
                <thead className="text-left text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="py-2">Channel</th>
                    <th>Orders</th>
                    <th>Revenue</th>
                    <th>Margin</th>
                  </tr>
                </thead>
                <tbody>
                  {kpis.by_channel.map((ch: any) => (
                    <tr key={ch.channel} className="border-b border-slate-800/50">
                      <td className="py-2 capitalize font-medium">{ch.channel}</td>
                      <td>{ch.orders}</td>
                      <td>{ch.gross_revenue.toLocaleString()}</td>
                      <td className="text-emerald-400">{ch.margin_pct}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-sm text-slate-400">Upload a sales CSV in Data Sources to populate unified channel analytics.</p>
            )}
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0f172a] p-5">
            <h2 className="font-semibold mb-3">Automated Business Suggestions</h2>
            <div className="space-y-3">
              {data?.suggestions?.length ? (
                data.suggestions.map((s: any, idx: number) => (
                  <div key={idx} className="rounded-lg border border-slate-700 bg-slate-900 p-3">
                    <div className="text-sm font-semibold text-emerald-300">{s.title}</div>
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
