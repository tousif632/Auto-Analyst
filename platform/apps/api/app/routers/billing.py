"""Billing, One-Time Licensing, Atomic Token Wallet & Razorpay/Stripe Webhooks Router."""
from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from fastapi.responses import Response

from packages.billing_core import CREDIT_PACKS, MICRO_USD_PER_USD, PLAN_CATALOG, WebhookVerificationError
from app.core.security_deps import AuthContext, get_current_auth, require_roles
from app.core.state import AppState, get_state
from app.schemas.api_schemas import CreateCheckoutRequest
from app.services.invoice_service import generate_invoice_pdf

router = APIRouter(prefix="/billing", tags=["Billing, License & Credits"])


@router.get("/plans")
def list_plans() -> dict:
    return {"plans": PLAN_CATALOG, "credit_packs": CREDIT_PACKS}


@router.get("/overview")
def billing_overview(ctx: AuthContext = Depends(get_current_auth), state: AppState = Depends(get_state)) -> dict:
    return {
        "license": state.org_licenses.get(ctx.org_id),
        "wallet": state.wallet.get_wallet(ctx.org_id),
        "ledger": [vars(e) for e in state.wallet.list_entries(ctx.org_id, limit=20)],
    }


@router.post("/checkout", status_code=status.HTTP_201_CREATED)
def create_checkout(
    payload: CreateCheckoutRequest,
    ctx: AuthContext = Depends(require_roles({"owner", "billing"})),
    state: AppState = Depends(get_state),
) -> dict:
    currency = payload.currency.upper()
    topup_micro_usd = 0
    if payload.purpose == "license":
        if not payload.plan_tier or payload.plan_tier not in PLAN_CATALOG:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Valid plan_tier required for license purchase.")
        plan = PLAN_CATALOG[payload.plan_tier]
        amount_minor = plan["price_inr_paise"] if currency == "INR" else plan["price_usd_cents"]
    else:
        if payload.credit_pack_id:
            pack = CREDIT_PACKS.get(payload.credit_pack_id)
            if not pack:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown credit_pack_id.")
            currency = pack["currency"]
            amount_minor = pack["amount_minor"]
            topup_micro_usd = int(pack["credit_micro_usd"])
        elif payload.topup_usd_cents:
            currency = "USD"
            amount_minor = int(payload.topup_usd_cents)
            topup_micro_usd = int(payload.topup_usd_cents) * (MICRO_USD_PER_USD // 100)
        else:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide credit_pack_id or topup_usd_cents.")

    provider = state.razorpay if payload.gateway == "razorpay" else state.stripe
    receipt = f"aa_{ctx.org_id[:8]}_{payload.purpose}"
    order = provider.create_order(
        amount_minor=amount_minor,
        currency=currency,
        receipt=receipt,
        purpose=payload.purpose,
        metadata={"org_id": ctx.org_id, "plan_tier": payload.plan_tier or "", "topup_usd_cents": str(payload.topup_usd_cents or 0)},
    )
    state.invoice_seq = getattr(state, "invoice_seq", 0) + 1
    invoice_number = f"AA-2026-{state.invoice_seq:04d}"
    state.payments[order.gateway_order_id] = {
        "org_id": ctx.org_id,
        "gateway": order.gateway,
        "purpose": payload.purpose,
        "plan_tier": payload.plan_tier,
        "credit_pack_id": payload.credit_pack_id,
        "topup_micro_usd": topup_micro_usd,
        "amount_minor": amount_minor,
        "currency": currency,
        "invoice_number": invoice_number,
        "status": "created",
    }
    state.append_audit(org_id=ctx.org_id, user_id=ctx.user_id, action="checkout_created")
    return {
        "gateway": order.gateway,
        "gateway_order_id": order.gateway_order_id,
        "amount_minor": order.amount_minor,
        "currency": order.currency,
        "checkout_payload": order.checkout_payload,
    }


def _fulfill_paid_order(state: AppState, gateway_event_id: str, order_id: str) -> dict:
    """Idempotently activate one-time license or credit prepaid token wallet."""
    if gateway_event_id in state.webhook_events:
        return {"ok": True, "duplicate": True}

    payment = state.payments.get(order_id)
    if not payment:
        return {"ok": False, "reason": "unknown_order"}

    org_id = payment["org_id"]
    with state.lock:
        state.webhook_events.add(gateway_event_id)
        payment["status"] = "paid"
        if payment["purpose"] == "license" and payment.get("plan_tier"):
            tier = payment["plan_tier"]
            plan = PLAN_CATALOG[tier]
            lic_jwt = state.licenses.issue_license(org_id=org_id, plan_tier=tier, edition="cloud_saas")
            state.org_licenses[org_id] = {
                "plan_tier": tier,
                "edition": "cloud_saas",
                "status": "active",
                "max_seats": plan["max_seats"],
                "max_connections": plan["max_connections"],
                "features": plan["features"],
                "signed_license_jwt": lic_jwt,
            }
        elif payment["purpose"] == "token_topup" and payment.get("topup_micro_usd"):
            state.wallet.topup(org_id, int(payment["topup_micro_usd"]), f"webhook:{gateway_event_id}")

    state.append_audit(org_id=org_id, user_id=None, action="payment_fulfilled")
    return {"ok": True, "duplicate": False}


@router.post("/webhooks/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(default=""),
    state: AppState = Depends(get_state),
) -> dict:
    raw = await request.body()
    try:
        valid = state.razorpay.verify_webhook(raw, x_razorpay_signature)
    except WebhookVerificationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    if not valid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Razorpay webhook signature.")
    body = json.loads(raw.decode("utf-8"))
    order_id = body.get("payload", {}).get("payment", {}).get("entity", {}).get("order_id", "")
    event_id = hashlib.sha256(raw).hexdigest()
    return _fulfill_paid_order(state, f"rzp:{event_id}", order_id)


@router.post("/webhooks/stripe")
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(default=""),
    state: AppState = Depends(get_state),
) -> dict:
    raw = await request.body()
    try:
        valid = state.stripe.verify_webhook(raw, stripe_signature)
    except WebhookVerificationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    if not valid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Stripe webhook signature.")
    body = json.loads(raw.decode("utf-8"))
    event_id = str(body.get("id") or hashlib.sha256(raw).hexdigest())
    order_id = str(body.get("data", {}).get("object", {}).get("id", ""))
    return _fulfill_paid_order(state, f"stripe:{event_id}", order_id)


@router.get("/invoices/{order_id}")
def download_invoice_pdf(
    order_id: str,
    ctx: AuthContext = Depends(require_roles({"owner", "billing"})),
    state: AppState = Depends(get_state),
) -> Response:
    payment = state.payments.get(order_id)
    if not payment or payment["org_id"] != ctx.org_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found.")
    org = state.orgs[ctx.org_id]
    pdf_bytes = generate_invoice_pdf(
        invoice_number=str(payment.get("invoice_number") or f"INV-{order_id[-8:].upper()}"),
        org_name=org["name"],
        currency=payment["currency"],
        amount_minor=int(payment["amount_minor"]),
        purpose=payment["purpose"],
        gateway=payment["gateway"],
        status=payment["status"],
        gst_or_tax_id=str(org.get("gstin_or_tax_id") or ""),
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="invoice_{order_id[-8:]}.pdf"'},
    )
