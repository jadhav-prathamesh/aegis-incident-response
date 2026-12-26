"""Entry point for running the API server."""

from __future__ import annotations

import sys

import uvicorn

from src.core.config import get_settings
from src.core.logging import get_logger

settings = get_settings()
logger = get_logger(__name__)


def _check_windows_uuid_utils() -> None:
    """Log an informational note if Windows Application Control blocks _uuid_utils.pyd."""
    if sys.platform != "win32":
        return
    try:
        import uuid_utils  # noqa: F401
    except ImportError as exc:
        logger.info(
            "Windows native uuid_utils extension unavailable; using stdlib uuid.uuid4() fallback",
            reason=str(exc),
        )


def main() -> None:
    """Start the API server with uvicorn."""
    _check_windows_uuid_utils()
    uvicorn.run(
        "src.api.app:app",
        host=settings.host,
        port=settings.port,
        workers=settings.workers,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
