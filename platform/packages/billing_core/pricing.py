"""Exact integer micro-USD pricing (1 USD = 1,000,000 micro-USD). Zero floats for balances."""
from __future__ import annotations

import math
from typing import Dict, Tuple

MICRO_USD_PER_USD = 1_000_000

# Upstream cost per 1,000 tokens in micro-USD: (input_per_1k, output_per_1k)
MODEL_RATES_MICRO_USD_PER_1K: Dict[str, Tuple[int, int]] = {
    "google/gemini-2.5-flash-lite": (100, 400),
    "google/gemini-2.5-flash": (300, 2500),
    "google/gemini-2.5-pro": (1250, 10000),
    "openai/gpt-4o-mini": (150, 600),
    "openai/gpt-4o": (2500, 10000),
    "anthropic/claude-sonnet-4": (3000, 15000),
    "groq/llama-3.3-70b": (590, 790),
    # Local / BYO-LLM never deduct from wallet
    "ollama/local": (0, 0),
}

# Explicit prepaid AI credit packs (no hardcoded FX conversion hacks!)
CREDIT_PACKS: Dict[str, dict] = {
    "pack_inr_500": {"currency": "INR", "amount_minor": 50000, "credit_micro_usd": 5_800_000, "label": "₹500 AI Credits"},
    "pack_inr_2000": {"currency": "INR", "amount_minor": 200000, "credit_micro_usd": 23_500_000, "label": "₹2,000 AI Credits"},
    "pack_inr_10000": {"currency": "INR", "amount_minor": 1000000, "credit_micro_usd": 118_000_000, "label": "₹10,000 AI Credits"},
    "pack_usd_10": {"currency": "USD", "amount_minor": 1000, "credit_micro_usd": 10_000_000, "label": "$10 AI Credits"},
    "pack_usd_50": {"currency": "USD", "amount_minor": 5000, "credit_micro_usd": 50_000_000, "label": "$50 AI Credits"},
    "pack_usd_200": {"currency": "USD", "amount_minor": 20000, "credit_micro_usd": 200_000_000, "label": "$200 AI Credits"},
}

# One-time software license catalog (INR minor = paise, USD minor = cents)
PLAN_CATALOG: Dict[str, dict] = {
    "starter": {
        "name": "Shop Starter (One-Time)",
        "price_inr_paise": 999900,   # ₹9,999
        "price_usd_cents": 14900,    # $149
        "max_seats": 1,
        "max_connections": 2,
        "cloud_updates_days": 365,
        "features": {
            "csv_upload": True,
            "unified_sales_dashboard": True,
            "byo_llm": True,
            "blind_mode": False,
            "amazon_spapi": False,
            "shopify": True,
            "automl_studio": False,
        },
    },
    "pro": {
        "name": "Business Pro (One-Time)",
        "price_inr_paise": 2999900,  # ₹29,999
        "price_usd_cents": 39900,    # $399
        "max_seats": 5,
        "max_connections": 10,
        "cloud_updates_days": 365,
        "features": {
            "csv_upload": True,
            "unified_sales_dashboard": True,
            "byo_llm": True,
            "blind_mode": True,
            "amazon_spapi": True,
            "shopify": True,
            "automl_studio": True,
        },
    },
    "enterprise": {
        "name": "Enterprise / Tech Team",
        "price_inr_paise": 9999900,  # ₹99,999
        "price_usd_cents": 129900,   # $1,299
        "max_seats": 50,
        "max_connections": 100,
        "cloud_updates_days": 365,
        "features": {
            "csv_upload": True,
            "unified_sales_dashboard": True,
            "byo_llm": True,
            "blind_mode": True,
            "amazon_spapi": True,
            "shopify": True,
            "automl_studio": True,
            "onprem_docker": True,
            "sso_saml": True,
        },
    },
}


def _rate_for(provider: str, model: str) -> Tuple[int, int]:
    key = f"{provider.lower()}/{model.lower()}"
    if key in MODEL_RATES_MICRO_USD_PER_1K:
        return MODEL_RATES_MICRO_USD_PER_1K[key]
    # Conservative default fallback so unknown models never under-bill
    return (500, 2000)


def calculate_billed_cost_micro_usd(
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    markup_ratio: float = 0.35,
) -> int:
    """Compute exact billed cost in integer micro-USD using ceiling rounding."""
    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("Token counts cannot be negative.")
    in_rate, out_rate = _rate_for(provider, model)
    raw = (input_tokens * in_rate + output_tokens * out_rate) / 1000.0
    billed = raw * (1.0 + max(0.0, markup_ratio))
    return int(math.ceil(billed))


def estimate_max_cost_micro_usd(
    provider: str,
    model: str,
    estimated_input_tokens: int,
    max_output_tokens: int = 1024,
    markup_ratio: float = 0.35,
) -> int:
    return calculate_billed_cost_micro_usd(
        provider=provider,
        model=model,
        input_tokens=estimated_input_tokens,
        output_tokens=max_output_tokens,
        markup_ratio=markup_ratio,
    )
