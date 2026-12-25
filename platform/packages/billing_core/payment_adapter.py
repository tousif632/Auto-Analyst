"""Unified Payment Gateway Adapter — Razorpay (India: UPI/GST) + Stripe (Global: Cards/VAT)."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict


class WebhookVerificationError(ValueError):
    """Raised when a payment gateway webhook signature fails HMAC validation."""


@dataclass
class CheckoutOrder:
    gateway: str
    gateway_order_id: str
    amount_minor: int
    currency: str
    purpose: str
    checkout_payload: Dict[str, Any]


class PaymentProvider(ABC):
    @abstractmethod
    def create_order(self, amount_minor: int, currency: str, receipt: str, purpose: str, metadata: Dict[str, str]) -> CheckoutOrder:
        """Create a payment order/session."""

    @abstractmethod
    def verify_webhook(self, raw_body: bytes, signature_header: str) -> bool:
        """Cryptographically verify webhook authenticity using constant-time comparison."""


class RazorpayAdapter(PaymentProvider):
    """India-first adapter supporting UPI, RuPay/Cards, Netbanking & GST invoices."""

    def __init__(self, key_id: str = "", key_secret: str = "", webhook_secret: str = "") -> None:
        self.key_id = key_id
        self.key_secret = key_secret
        self.webhook_secret = webhook_secret

    def create_order(self, amount_minor: int, currency: str, receipt: str, purpose: str, metadata: Dict[str, str]) -> CheckoutOrder:
        if self.key_id and self.key_secret:
            import httpx  # lazy import

            resp = httpx.post(
                "https://api.razorpay.com/v1/orders",
                auth=(self.key_id, self.key_secret),
                json={
                    "amount": amount_minor,
                    "currency": currency.upper(),
                    "receipt": receipt[:40],
                    "notes": {**metadata, "purpose": purpose},
                },
                timeout=15.0,
            )
            resp.raise_for_status()
            data = resp.json()
            order_id = data["id"]
        else:
            # Sandbox stub when keys are not configured
            order_id = f"order_rzp_test_{secrets.token_hex(8)}"

        return CheckoutOrder(
            gateway="razorpay",
            gateway_order_id=order_id,
            amount_minor=amount_minor,
            currency=currency.upper(),
            purpose=purpose,
            checkout_payload={"key_id": self.key_id or "rzp_test_unconfigured", "order_id": order_id},
        )

    def verify_webhook(self, raw_body: bytes, signature_header: str) -> bool:
        if not self.webhook_secret:
            raise WebhookVerificationError("RAZORPAY_WEBHOOK_SECRET is not configured.")
        expected = hmac.new(self.webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature_header.strip())


class StripeAdapter(PaymentProvider):
    """Global adapter supporting Cards, Apple/Google Pay & Stripe Tax/VAT."""

    def __init__(self, secret_key: str = "", webhook_secret: str = "") -> None:
        self.secret_key = secret_key
        self.webhook_secret = webhook_secret

    def create_order(self, amount_minor: int, currency: str, receipt: str, purpose: str, metadata: Dict[str, str]) -> CheckoutOrder:
        if self.secret_key:
            import httpx

            resp = httpx.post(
                "https://api.stripe.com/v1/payment_intents",
                headers={"Authorization": f"Bearer {self.secret_key}"},
                data={
                    "amount": str(amount_minor),
                    "currency": currency.lower(),
                    "metadata[receipt]": receipt,
                    "metadata[purpose]": purpose,
                    **{f"metadata[{k}]": v for k, v in metadata.items()},
                },
                timeout=15.0,
            )
            resp.raise_for_status()
            data = resp.json()
            order_id = data["id"]
            client_secret = data.get("client_secret", "")
        else:
            order_id = f"pi_stripe_test_{secrets.token_hex(8)}"
            client_secret = f"{order_id}_secret_test"

        return CheckoutOrder(
            gateway="stripe",
            gateway_order_id=order_id,
            amount_minor=amount_minor,
            currency=currency.upper(),
            purpose=purpose,
            checkout_payload={"payment_intent_id": order_id, "client_secret": client_secret},
        )

    def verify_webhook(self, raw_body: bytes, signature_header: str) -> bool:
        if not self.webhook_secret:
            raise WebhookVerificationError("STRIPE_WEBHOOK_SECRET is not configured.")
        # Stripe-Signature format: t=<timestamp>,v1=<hex_sig>
        parts = dict(item.split("=", 1) for item in signature_header.split(",") if "=" in item)
        timestamp = parts.get("t", "")
        sig_v1 = parts.get("v1", "")
        if not timestamp or not sig_v1:
            return False
        signed_payload = f"{timestamp}.".encode("utf-8") + raw_body
        expected = hmac.new(self.webhook_secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, sig_v1)
