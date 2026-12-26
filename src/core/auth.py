"""API-key authentication dependency for FastAPI routes."""

from __future__ import annotations

import hmac

from fastapi import HTTPException, Request

from src.core.config import get_settings


def _extract_token(request: Request, header_name: str) -> str:
    """Read token from X-API-Key (or configured header) or Bearer Authorization."""
    direct = request.headers.get(header_name, "").strip()
    if direct:
        return direct
    auth_header = request.headers.get("Authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return ""


async def verify_api_key(request: Request) -> None:
    """Enforce API-key auth whenever configured or in non-development environments."""
    settings = get_settings()
    expected = settings.security.api_key.strip()
    env = settings.environment.strip().lower()

    if not expected:
        if env != "development" and settings.security.require_auth_in_prod:
            raise HTTPException(
                status_code=503,
                detail="Authentication misconfigured: SECURITY_API_KEY must be set in non-development environments.",
            )
        return

    provided = _extract_token(request, settings.security.api_key_header)
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API key.")
