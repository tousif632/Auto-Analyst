"""Production E-Commerce Connectors: Shopify, Amazon SP-API & WooCommerce.

All connectors immediately pseudonymize customer emails/phones/order IDs using
per-tenant salted SHA-256 hashing BEFORE returning UnifiedOrder objects, satisfying
Amazon DPP and DPDP/GDPR data minimization requirements.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
from typing import Any, Dict, List, Optional

from .commerce_schema import UnifiedOrder
from .csv_ingester import hash_customer_identifier


class ShopifyConnector:
    """Shopify Admin API + HMAC-SHA256 Webhook verification & order normalizer."""

    def __init__(self, shop_domain: str, access_token: str = "", webhook_secret: str = "") -> None:
        self.shop_domain = shop_domain.strip().lower().replace("https://", "").strip("/")
        self.access_token = access_token
        self.webhook_secret = webhook_secret

    def verify_webhook(self, raw_body: bytes, hmac_header: str) -> bool:
        if not self.webhook_secret:
            raise ValueError("Shopify webhook_secret not configured.")
        digest = hmac.new(self.webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).digest()
        expected = base64.b64encode(digest).decode("ascii")
        return hmac.compare_digest(expected, hmac_header.strip())

    def normalize_orders(self, raw_orders: List[Dict[str, Any]], tenant_salt: str) -> List[UnifiedOrder]:
        out: List[UnifiedOrder] = []
        for order in raw_orders:
            oid = str(order.get("name") or order.get("id") or "")
            created = str(order.get("created_at", "2026-01-01"))[:10]
            currency = str(order.get("currency", "USD")).upper()
            email = str(order.get("email") or order.get("customer", {}).get("email", ""))
            total = float(order.get("total_price", 0) or 0)
            discount = float(order.get("total_discounts", 0) or 0)
            tax = float(order.get("total_tax", 0) or 0)
            shipping = sum(float(s.get("price", 0) or 0) for s in order.get("shipping_lines", []))
            refunds = sum(
                float(t.get("amount", 0) or 0)
                for r in order.get("refunds", [])
                for t in r.get("transactions", [])
            )
            status = str(order.get("financial_status", "paid"))
            lines = order.get("line_items") or [{}]
            first = lines[0]
            out.append(
                UnifiedOrder(
                    order_id_hash=hash_customer_identifier(oid, tenant_salt),
                    channel="shopify",
                    order_date=created,
                    currency=currency,
                    gross_amount=total,
                    discount_amount=discount,
                    tax_amount=tax,
                    marketplace_fee=round(total * 0.02, 2),  # Payment gateway estimate; reconciled on payout sync
                    shipping_cost=shipping,
                    refund_amount=refunds,
                    status=status,
                    sku=str(first.get("sku") or "SHOPIFY-SKU"),
                    product_name=str(first.get("title") or "Shopify Product"),
                    quantity=sum(int(li.get("quantity", 1) or 1) for li in lines),
                    customer_token=hash_customer_identifier(email, tenant_salt),
                )
            )
        return out

    async def fetch_orders(self, updated_at_min: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        if not self.access_token:
            raise RuntimeError("Shopify Admin access token required for live sync.")
        import httpx

        params: Dict[str, Any] = {"status": "any", "limit": min(limit, 250)}
        if updated_at_min:
            params["updated_at_min"] = updated_at_min
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(
                f"https://{self.shop_domain}/admin/api/2025-01/orders.json",
                headers={"X-Shopify-Access-Token": self.access_token},
                params=params,
            )
            resp.raise_for_status()
            return list(resp.json().get("orders", []))


class AmazonSPAPIConnector:
    """Amazon Selling Partner API (SP-API) connector — LWA OAuth2 + strict DPP PII hashing."""

    _REGION_ENDPOINTS = {
        "eu": "https://sellingpartnerapi-eu.amazon.com",  # Covers India (amazon.in) & EU
        "na": "https://sellingpartnerapi-na.amazon.com",
        "fe": "https://sellingpartnerapi-fe.amazon.com",
    }

    def __init__(
        self,
        lwa_client_id: str,
        lwa_client_secret: str,
        refresh_token: str,
        marketplace_id: str = "A21TJRUUN4KGV",  # Amazon.in
        region: str = "eu",
    ) -> None:
        self.lwa_client_id = lwa_client_id
        self.lwa_client_secret = lwa_client_secret
        self.refresh_token = refresh_token
        self.marketplace_id = marketplace_id
        self.endpoint = self._REGION_ENDPOINTS.get(region.lower(), self._REGION_ENDPOINTS["eu"])

    async def exchange_lwa_token(self) -> str:
        import httpx

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.amazon.com/auth/o2/token",
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": self.refresh_token,
                    "client_id": self.lwa_client_id,
                    "client_secret": self.lwa_client_secret,
                },
            )
            resp.raise_for_status()
            return str(resp.json()["access_token"])

    def normalize_orders(self, raw_orders: List[Dict[str, Any]], tenant_salt: str) -> List[UnifiedOrder]:
        """Strip Amazon buyer PII immediately upon ingest per SP-API DPP."""
        out: List[UnifiedOrder] = []
        for o in raw_orders:
            oid = str(o.get("AmazonOrderId", ""))
            date_str = str(o.get("PurchaseDate", "2026-01-01"))[:10]
            order_total = o.get("OrderTotal") or {}
            gross = float(order_total.get("Amount", 0) or 0)
            currency = str(order_total.get("CurrencyCode", "INR")).upper()
            buyer_raw = str(o.get("BuyerInfo", {}).get("BuyerEmail", ""))
            status = str(o.get("OrderStatus", "Shipped"))
            # Approximate referral/FBA fee if settlement report not yet joined
            est_fee = float(o.get("MarketplaceFee", round(gross * 0.15, 2)) or 0)
            out.append(
                UnifiedOrder(
                    order_id_hash=hash_customer_identifier(oid, tenant_salt),
                    channel="amazon",
                    order_date=date_str,
                    currency=currency,
                    gross_amount=gross,
                    marketplace_fee=est_fee,
                    status=status,
                    sku=str(o.get("SellerSKU") or "AMZ-SKU"),
                    product_name=str(o.get("Title") or "Amazon Item"),
                    quantity=int(o.get("NumberOfItemsShipped", 1) or 1),
                    customer_token=hash_customer_identifier(buyer_raw, tenant_salt),
                )
            )
        return out


class WooCommerceConnector:
    """WooCommerce REST v3 + HMAC-SHA256 Webhook verification & order normalizer."""

    def __init__(self, store_url: str, consumer_key: str = "", consumer_secret: str = "", webhook_secret: str = "") -> None:
        self.store_url = store_url.rstrip("/")
        self.consumer_key = consumer_key
        self.consumer_secret = consumer_secret
        self.webhook_secret = webhook_secret

    def verify_webhook(self, raw_body: bytes, signature_header: str) -> bool:
        if not self.webhook_secret:
            raise ValueError("WooCommerce webhook_secret not configured.")
        digest = hmac.new(self.webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).digest()
        expected = base64.b64encode(digest).decode("ascii")
        return hmac.compare_digest(expected, signature_header.strip())

    def normalize_orders(self, raw_orders: List[Dict[str, Any]], tenant_salt: str) -> List[UnifiedOrder]:
        out: List[UnifiedOrder] = []
        for o in raw_orders:
            oid = str(o.get("id", ""))
            created = str(o.get("date_created", "2026-01-01"))[:10]
            currency = str(o.get("currency", "INR")).upper()
            email = str(o.get("billing", {}).get("email", ""))
            total = float(o.get("total", 0) or 0)
            discount = float(o.get("discount_total", 0) or 0)
            shipping = float(o.get("shipping_total", 0) or 0)
            tax = float(o.get("total_tax", 0) or 0)
            lines = o.get("line_items") or [{}]
            first = lines[0]
            out.append(
                UnifiedOrder(
                    order_id_hash=hash_customer_identifier(oid, tenant_salt),
                    channel="woocommerce",
                    order_date=created,
                    currency=currency,
                    gross_amount=total,
                    discount_amount=discount,
                    tax_amount=tax,
                    shipping_cost=shipping,
                    status=str(o.get("status", "completed")),
                    sku=str(first.get("sku") or "WOO-SKU"),
                    product_name=str(first.get("name") or "WooCommerce Product"),
                    quantity=sum(int(li.get("quantity", 1) or 1) for li in lines),
                    customer_token=hash_customer_identifier(email, tenant_salt),
                )
            )
        return out
