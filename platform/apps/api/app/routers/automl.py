"""Isolated Single-Button AutoML Studio Router.

Keeps heavy ML libraries (xgboost, scikit-learn) completely out of the fast main API.
In production, jobs enqueue onto the dedicated `automl_worker` pool.
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security_deps import AuthContext, get_current_auth, require_roles
from app.core.state import AppState, get_state
from app.schemas.api_schemas import AutoMLJobRequest

router = APIRouter(prefix="/automl", tags=["AutoML Studio (Optional)"])


@router.post("/jobs", status_code=status.HTTP_202_ACCEPTED)
def launch_automl_job(
    payload: AutoMLJobRequest,
    ctx: AuthContext = Depends(require_roles({"owner", "admin", "analyst"})),
    state: AppState = Depends(get_state),
) -> dict:
    lic = state.org_licenses.get(ctx.org_id, {})
    features = lic.get("features", {})
    if lic.get("plan_tier") not in {"trial", "pro", "enterprise"} and not features.get("automl_studio"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="AutoML Studio requires Business Pro or Enterprise license.",
        )

    job_id = state.new_id()
    job = {
        "id": job_id,
        "org_id": ctx.org_id,
        "target_column": payload.target_column,
        "task_type": payload.task_type,
        "status": "queued_for_isolated_worker",
        "worker_queue": "automl_worker",
        "created_at": time.time(),
    }
    state.automl_jobs[job_id] = job
    state.append_audit(org_id=ctx.org_id, user_id=ctx.user_id, action="automl_job_queued")
    return job


@router.get("/jobs/{job_id}")
def get_automl_job(
    job_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    state: AppState = Depends(get_state),
) -> dict:
    job = state.automl_jobs.get(job_id)
    if not job or job["org_id"] != ctx.org_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AutoML job not found.")
    return job
