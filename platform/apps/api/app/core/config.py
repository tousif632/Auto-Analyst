"""Environment-driven application configuration (zero hardcoded secrets)."""
from __future__ import annotations

import os
import secrets
from functools import lru_cache
from typing import List


class Settings:
    def __init__(self) -> None:
        self.app_env: str = os.getenv("APP_ENV", "development")
        self.app_name: str = os.getenv("APP_NAME", "Auto Analyst Platform")
        self.app_debug: bool = os.getenv("APP_DEBUG", "false").lower() == "true"

        raw_origins = os.getenv("API_CORS_ORIGINS", "http://localhost:3000")
        self.cors_origins: List[str] = [o.strip() for o in raw_origins.split(",") if o.strip()]

        self.database_url: str = os.getenv("DATABASE_URL", "")
        self.redis_url: str = os.getenv("REDIS_URL", "")

        # Ephemeral dev key generated ONLY in development; production MUST set env var
        kek = os.getenv("MASTER_KEK_HEX", "").strip()
        if not kek or set(kek) == {"0"}:
            if self.app_env == "production":
                raise RuntimeError("MASTER_KEK_HEX must be set to a strong 64-hex-char key in production.")
            kek = secrets.token_hex(32)
        self.master_kek_hex: str = kek

        self.jwt_access_ttl_seconds: int = int(os.getenv("JWT_ACCESS_TTL_MINUTES", "15")) * 60
        self.jwt_refresh_ttl_days: int = int(os.getenv("JWT_REFRESH_TTL_DAYS", "30"))
        self.jwt_private_key_b64: str = os.getenv("JWT_PRIVATE_KEY_B64", "")
        self.jwt_public_key_b64: str = os.getenv("JWT_PUBLIC_KEY_B64", "")
        self.license_private_key_b64: str = os.getenv("LICENSE_PRIVATE_KEY_B64", "")
        self.license_public_key_b64: str = os.getenv("LICENSE_PUBLIC_KEY_B64", "")

        self.cookie_secure: bool = os.getenv("COOKIE_SECURE", "true").lower() == "true"
        self.cookie_samesite: str = os.getenv("COOKIE_SAMESITE", "strict")

        # Built-in LLM gateway
        self.default_llm_provider: str = os.getenv("DEFAULT_LLM_PROVIDER", "google")
        self.default_llm_model: str = os.getenv("DEFAULT_LLM_MODEL", "gemini-2.5-flash-lite")
        self.google_api_key: str = os.getenv("GOOGLE_API_KEY", "")
        self.openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
        self.anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
        self.groq_api_key: str = os.getenv("GROQ_API_KEY", "")
        self.ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self.llm_markup_ratio: float = float(os.getenv("LLM_MARKUP_RATIO", "0.35"))

        # Payments
        self.razorpay_key_id: str = os.getenv("RAZORPAY_KEY_ID", "")
        self.razorpay_key_secret: str = os.getenv("RAZORPAY_KEY_SECRET", "")
        self.razorpay_webhook_secret: str = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")
        self.stripe_secret_key: str = os.getenv("STRIPE_SECRET_KEY", "")
        self.stripe_webhook_secret: str = os.getenv("STRIPE_WEBHOOK_SECRET", "")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
