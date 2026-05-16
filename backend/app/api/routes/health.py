"""Health check route."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "service": "Drone Ontology API",
        "version": "0.1.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
