"""Health and readiness endpoints."""

from fastapi import APIRouter, Response

from src.core.config import get_settings
from src.core.database import check_sync_db_ready

router = APIRouter()
settings = get_settings()


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "healthy", "version": settings.app_version}


@router.get("/ready")
async def readiness_check(response: Response) -> dict[str, str]:
    """Readiness probe verifying database connectivity."""
    db_ok = check_sync_db_ready()
    if not db_ok:
        response.status_code = 503
        return {"status": "degraded", "database": "unreachable"}
    return {"status": "ready", "database": "connected"}


@router.get("/info")
async def platform_info() -> dict[str, str | bool]:
    """Basic platform metadata."""
    current = get_settings()
    return {
        "name": current.app_name,
        "version": current.app_version,
        "environment": current.environment,
        "dry_run_default": current.self_healing.dry_run,
    }
