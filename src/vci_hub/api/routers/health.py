"""Liveness + readiness + version."""

from __future__ import annotations

from fastapi import APIRouter

from vci_hub import __version__
from vci_hub.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@router.get("/readyz")
def readyz() -> dict:
    return {"status": "ok"}


@router.get("/version")
def version() -> dict:
    s = get_settings()
    return {
        "version": __version__,
        "app_env": s.app_env,
        "connector_mode": s.connector_mode,
        "llm_provider": s.llm_provider,
    }
