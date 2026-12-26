"""FastAPI application for the Aegis platform."""

from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from src.api.routes import agents, approvals, health, incidents, integrations, monitoring, validation
from src.core.auth import verify_api_key
from src.core.config import get_settings
from src.core.database import init_db
from src.core.logging import get_logger
from src.core.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL

logger = get_logger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    logger.info("Starting API", version=settings.app_version, dry_run=settings.self_healing.dry_run)
    await init_db()
    yield
    logger.info("Shutting down API")


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.security.cors_origins,
        allow_credentials=settings.security.cors_allow_credentials,
        allow_methods=settings.security.cors_allow_methods,
        allow_headers=settings.security.cors_allow_headers,
    )

    @app.middleware("http")
    async def record_metrics_middleware(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        elapsed = time.perf_counter() - start
        route = request.scope.get("route")
        path_label = getattr(route, "path", request.url.path)
        HTTP_REQUESTS_TOTAL.labels(
            method=request.method,
            path=path_label,
            status=str(response.status_code),
        ).inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(
            method=request.method,
            path=path_label,
        ).observe(elapsed)
        return response

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        """Expose Prometheus metrics matching config/prometheus.yml."""
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    auth_deps = [Depends(verify_api_key)]
    prefix = settings.api_prefix
    app.include_router(health.router, tags=["health"])
    app.include_router(
        incidents.router, prefix=f"{prefix}/incidents", tags=["incidents"], dependencies=auth_deps
    )
    app.include_router(
        agents.router, prefix=f"{prefix}/agents", tags=["agents"], dependencies=auth_deps
    )
    app.include_router(
        approvals.router, prefix=f"{prefix}/approvals", tags=["approvals"], dependencies=auth_deps
    )
    app.include_router(
        monitoring.router, prefix=f"{prefix}/monitoring", tags=["monitoring"], dependencies=auth_deps
    )
    app.include_router(
        validation.router, prefix=f"{prefix}/validation", tags=["validation"], dependencies=auth_deps
    )
    app.include_router(
        integrations.router, prefix=f"{prefix}/integrations", tags=["integrations"]
    )

    return app


app = create_app()
