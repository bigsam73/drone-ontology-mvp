"""FastAPI application factory."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app

from app.core.config import settings
from app.core.database import neo4j_conn
from app.core.redis import redis_conn
from app.api.routes import health, auth, ontology, ws
from app.models.schema import run_migrations

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle: connect to DB, run migrations, then start."""
    logging.basicConfig(level=getattr(logging, settings.LOG_LEVEL.upper(), logging.DEBUG))
    logger.info("Starting %s v0.1.0", settings.APP_NAME)

    # Connect to Neo4j
    await neo4j_conn.connect()

    # Run schema migrations
    try:
        async with neo4j_conn.session() as session:
            await run_migrations(session)
    except Exception as exc:
        logger.warning("Migration error (non-fatal): %s", exc)

    # Connect to Redis
    try:
        await redis_conn.connect()
        logger.info("Redis connected")
    except Exception as exc:
        logger.warning("Redis not available (non-fatal): %s", exc)

    yield

    # Shutdown
    await neo4j_conn.disconnect()
    await redis_conn.disconnect()
    logger.info("%s stopped", settings.APP_NAME)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title=settings.APP_NAME,
        description="Palantir-style ontology layer for drone operations",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS.split(","),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Mount Prometheus metrics
    metrics_app = make_asgi_app()
    app.mount("/metrics", metrics_app)

    # Include routers
    app.include_router(health.router)
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(ontology.router, prefix="/api/v1")
    app.include_router(ws.router)

    @app.get("/")
    async def root():
        return {
            "service": settings.APP_NAME,
            "version": "0.1.0",
            "docs": "/docs",
            "health": "/health",
            "metrics": "/metrics",
            "api": "/api/v1",
            "websocket": "/ws (subscribe), /ws/telemetry (drone agents)",
        }

    return app


app = create_app()
