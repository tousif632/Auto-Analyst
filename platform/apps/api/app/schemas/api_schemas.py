"""Pydantic v2 API Request / Response Schemas."""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


# --- Auth & Profile ---
class SignupRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=120)
    org_name: str = Field(..., min_length=2, max_length=120)
    country: str = Field(default="IN", min_length=2, max_length=2)
    currency: str = Field(default="INR", min_length=3, max_length=3)


class LoginRequest(BaseModel):
    email: str
    password: str
    device_name: str = "Web Browser"


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[str] = None
    timezone: Optional[str] = None
    preferred_lang: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: Dict[str, Any]
    org: Dict[str, Any]
    workspace: Dict[str, Any]
    role: str


# --- Workspace / Settings / BYO-LLM ---
class PrivacyModeUpdateRequest(BaseModel):
    privacy_mode: Literal["blind", "aggregate_only", "local_airgapped"]


class TeamInviteRequest(BaseModel):
    email: str
    role: Literal["admin", "analyst", "viewer", "billing"]


class LLMConfigRequest(BaseModel):
    mode: Literal["builtin", "byo_key", "local_ollama"]
    provider: Literal["google", "openai", "anthropic", "groq", "ollama"] = "google"
    model_name: str = "gemini-2.5-flash-lite"
    api_key: Optional[str] = None
    base_url: Optional[str] = None


# --- Data Sources ---
class SQLConnectionRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    db_type: Literal["postgres", "postgresql", "supabase", "mysql"]
    host: str
    port: int = 5432
    user: str
    password: str
    database: str
    ssl_mode: str = "require"
    privacy_mode: Literal["blind", "aggregate_only", "local_airgapped"] = "blind"


# --- Zero-Trust Query & RAG ---
class AskAIRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    sql_draft: Optional[str] = None  # Optional for tech teams testing SQL firewall directly
    semantic_query: Optional[Dict[str, Any]] = None  # Structured SemanticQueryDSL intent
    connection_id: Optional[str] = None  # Live read-only SQL proxy target (tech teams)
    privacy_mode_override: Optional[Literal["blind", "aggregate_only", "local_airgapped"]] = None


class RAGIngestRequest(BaseModel):
    source_name: str = Field(..., min_length=2, max_length=120)
    source_type: Literal["policy_doc", "catalog", "schema_meta", "sales_summary"] = "policy_doc"
    content: str = Field(..., min_length=5, max_length=200_000)
    allowed_roles: List[str] = Field(default_factory=lambda: ["owner", "admin", "analyst", "viewer"])


class RAGSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    top_k: int = Field(default=5, ge=1, le=20)


# --- Billing ---
class CreateCheckoutRequest(BaseModel):
    gateway: Literal["razorpay", "stripe"] = "razorpay"
    purpose: Literal["license", "token_topup"]
    plan_tier: Optional[Literal["starter", "pro", "enterprise"]] = None
    credit_pack_id: Optional[str] = None
    topup_usd_cents: Optional[int] = Field(default=None, ge=500, le=100000)
    currency: str = "INR"


class TOTPVerifyRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=8)


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(..., min_length=16)
    new_password: str = Field(..., min_length=8, max_length=128)


# --- Isolated AutoML Button ---
class AutoMLJobRequest(BaseModel):
    target_column: str
    task_type: Literal["classification", "regression", "forecasting"] = "regression"
    notes: Optional[str] = None
