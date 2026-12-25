"""Canonical Unified Commerce Schema & Automated Business Insights Engine.

Unifies sales from Amazon, Shopify, WooCommerce, Flipkart, and Offline POS/Tally
into one KPI & suggestion layer — runs instantly with zero live LLM calls!
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, asdict
from typing import Any, Dict, List


@dataclass
class UnifiedOrder:
    order_id_hash: str
    channel: str            # amazon | shopify | woocommerce | offline_pos | custom_csv
    order_date: str         # YYYY-MM-DD
    currency: str
    gross_amount: float
    discount_amount: float = 0.0
    tax_amount: float = 0.0
    marketplace_fee: float = 0.0
    shipping_cost: float = 0.0
    refund_amount: float = 0.0
    cogs_amount: float = 0.0
    status: str = "completed"
    sku: str = "UNKNOWN"
    product_name: str = "Unnamed Product"
    category: str = "General"
    quantity: int = 1
    customer_token: str = ""  # SHA-256 salted hash — NEVER raw email/phone!

    @property
    def net_profit_est(self) -> float:
        return round(
            self.gross_amount
            - self.discount_amount
            - self.marketplace_fee
            - self.shipping_cost
            - self.refund_amount
            - self.cogs_amount,
            2,
        )

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["net_profit_est"] = self.net_profit_est
        return d


class CommerceInsightEngine:
    """Computes instant KPIs and actionable shop-owner suggestions from unified orders."""

    def compute_kpis(self, orders: List[UnifiedOrder]) -> Dict[str, Any]:
        if not orders:
            return {
                "total_orders": 0,
                "gross_revenue": 0.0,
                "net_profit_est": 0.0,
                "total_fees": 0.0,
                "total_refunds": 0.0,
                "avg_order_value": 0.0,
                "profit_margin_pct": 0.0,
                "return_rate_pct": 0.0,
                "unique_customers": 0,
                "by_channel": [],
                "top_products": [],
                "daily_trend": [],
            }

        gross = sum(o.gross_amount for o in orders)
        fees = sum(o.marketplace_fee for o in orders)
        refunds = sum(o.refund_amount for o in orders)
        net_profit = sum(o.net_profit_est for o in orders)
        refunded_orders = sum(1 for o in orders if o.refund_amount > 0 or "refund" in o.status.lower() or "return" in o.status.lower())
        customers = {o.customer_token for o in orders if o.customer_token}

        by_channel: Dict[str, Dict[str, float]] = defaultdict(lambda: {"orders": 0, "gross_revenue": 0.0, "net_profit": 0.0, "fees": 0.0, "refunds": 0.0})
        by_product: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"sku": "", "product_name": "", "units": 0, "revenue": 0.0, "profit": 0.0})
        by_day: Dict[str, Dict[str, float]] = defaultdict(lambda: {"revenue": 0.0, "profit": 0.0, "orders": 0})

        for o in orders:
            ch = by_channel[o.channel]
            ch["orders"] += 1
            ch["gross_revenue"] += o.gross_amount
            ch["net_profit"] += o.net_profit_est
            ch["fees"] += o.marketplace_fee
            ch["refunds"] += o.refund_amount

            p = by_product[o.sku]
            p["sku"] = o.sku
            p["product_name"] = o.product_name
            p["units"] += o.quantity
            p["revenue"] += o.gross_amount
            p["profit"] += o.net_profit_est

            d = by_day[o.order_date]
            d["revenue"] += o.gross_amount
            d["profit"] += o.net_profit_est
            d["orders"] += 1

        channel_list = [
            {
                "channel": ch,
                "orders": int(vals["orders"]),
                "gross_revenue": round(vals["gross_revenue"], 2),
                "net_profit": round(vals["net_profit"], 2),
                "fees": round(vals["fees"], 2),
                "refunds": round(vals["refunds"], 2),
                "margin_pct": round((vals["net_profit"] / vals["gross_revenue"] * 100.0), 2) if vals["gross_revenue"] > 0 else 0.0,
            }
            for ch, vals in sorted(by_channel.items(), key=lambda kv: kv[1]["gross_revenue"], reverse=True)
        ]

        top_products = [
            {
                **vals,
                "revenue": round(vals["revenue"], 2),
                "profit": round(vals["profit"], 2),
            }
            for vals in sorted(by_product.values(), key=lambda x: x["revenue"], reverse=True)[:10]
        ]

        daily_trend = [
            {"date": dt, "revenue": round(v["revenue"], 2), "profit": round(v["profit"], 2), "orders": int(v["orders"])}
            for dt, v in sorted(by_day.items())
        ]

        return {
            "total_orders": len(orders),
            "gross_revenue": round(gross, 2),
            "net_profit_est": round(net_profit, 2),
            "total_fees": round(fees, 2),
            "total_refunds": round(refunds, 2),
            "avg_order_value": round(gross / len(orders), 2),
            "profit_margin_pct": round((net_profit / gross * 100.0), 2) if gross > 0 else 0.0,
            "return_rate_pct": round((refunded_orders / len(orders) * 100.0), 2),
            "unique_customers": len(customers),
            "by_channel": channel_list,
            "top_products": top_products,
            "daily_trend": daily_trend,
        }

    def generate_suggestions(self, kpis: Dict[str, Any]) -> List[Dict[str, str]]:
        suggestions: List[Dict[str, str]] = []
        channels = kpis.get("by_channel", [])

        # Channel margin comparison alert
        if len(channels) >= 2:
            best = max(channels, key=lambda c: c["margin_pct"])
            worst = min(channels, key=lambda c: c["margin_pct"])
            if best["margin_pct"] - worst["margin_pct"] >= 8.0:
                suggestions.append({
                    "type": "margin_alert",
                    "severity": "warning",
                    "title": f"{worst['channel'].title()} margin trails {best['channel'].title()} by {best['margin_pct'] - worst['margin_pct']:.1f}%",
                    "summary": (
                        f"Your margin on {worst['channel']} is {worst['margin_pct']}% vs {best['margin_pct']}% on "
                        f"{best['channel']} due to higher fees/refunds. Shift repeat buyers toward your higher-margin channel."
                    ),
                })

        # High return rate alert
        if kpis.get("return_rate_pct", 0.0) >= 8.0:
            suggestions.append({
                "type": "anomaly",
                "severity": "critical",
                "title": f"High return rate detected ({kpis['return_rate_pct']}%)",
                "summary": "Review top-returned SKUs for sizing, packaging damage, or listing mismatch to recover lost margin.",
            })

        # Negative profit SKU warning
        for prod in kpis.get("top_products", []):
            if prod["profit"] < 0:
                suggestions.append({
                    "type": "margin_alert",
                    "severity": "critical",
                    "title": f"SKU {prod['sku']} ({prod['product_name']}) is losing money",
                    "summary": f"Revenue is {prod['revenue']} but net profit is {prod['profit']}. Raise price, reduce ads, or renegotiate supplier COGS.",
                })

        if not suggestions and kpis.get("total_orders", 0) > 0:
            suggestions.append({
                "type": "revenue_spike",
                "severity": "info",
                "title": "Healthy multi-channel performance",
                "summary": f"Overall profit margin is {kpis['profit_margin_pct']}% across {kpis['total_orders']} orders. Connect inventory & ad-spend feeds to unlock stockout and ROAS alerts.",
            })

        return suggestions
