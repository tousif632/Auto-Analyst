"""Data Studio Router — Deterministic CSV profiling, cleaning & deduplication (zero LLM leakage)."""
from __future__ import annotations

import io
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response

from packages.security.pii_redactor import classify_column_pii
from app.core.security_deps import AuthContext, require_roles

router = APIRouter(prefix="/data-studio", tags=["Data Studio (Clean & Profile)"])


@router.post("/profile")
async def profile_csv(
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(require_roles({"owner", "admin", "analyst"})),
) -> dict:
    raw = await file.read()
    if len(raw) > 25 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="File exceeds 25MB limit.")
    df = pd.read_csv(io.BytesIO(raw))
    columns = []
    for col in df.columns:
        series = df[col]
        columns.append({
            "name": str(col),
            "dtype": str(series.dtype),
            "missing_count": int(series.isna().sum()),
            "missing_pct": round(float(series.isna().mean() * 100.0), 2),
            "unique_count": int(series.nunique(dropna=True)),
            "pii_tag": classify_column_pii(str(col)),
        })
    return {
        "rows": int(len(df)),
        "columns_count": int(len(df.columns)),
        "duplicate_rows": int(df.duplicated().sum()),
        "columns": columns,
        "llm_exposed": False,
    }


@router.post("/clean")
async def clean_csv(
    file: UploadFile = File(...),
    drop_duplicates: bool = Form(default=True),
    missing_strategy: Literal["keep", "drop_rows", "fill_median_mode"] = Form(default="fill_median_mode"),
    drop_pii_columns: bool = Form(default=True),
    ctx: AuthContext = Depends(require_roles({"owner", "admin", "analyst"})),
) -> Response:
    raw = await file.read()
    df = pd.read_csv(io.BytesIO(raw))
    if drop_duplicates:
        df = df.drop_duplicates()

    if drop_pii_columns:
        keep_cols = [c for c in df.columns if classify_column_pii(str(c)) == "NONE"]
        df = df[keep_cols]

    if missing_strategy == "drop_rows":
        df = df.dropna()
    elif missing_strategy == "fill_median_mode":
        for col in df.columns:
            if df[col].isna().any():
                if pd.api.types.is_numeric_dtype(df[col]):
                    df[col] = df[col].fillna(df[col].median())
                else:
                    mode = df[col].mode()
                    df[col] = df[col].fillna(mode.iloc[0] if not mode.empty else "unknown")

    out_csv = df.to_csv(index=False).encode("utf-8")
    return Response(
        content=out_csv,
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="cleaned_dataset.csv"',
            "X-Cleaned-Rows": str(len(df)),
            "X-LLM-Exposed": "false",
        },
    )
