"""
FastAPI application entrypoint.

Lifespan: initializes DB tables on startup, disposes on shutdown.
CORS: open for development, restrict in production.
Routers: webhook + routes under /api/v1.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import close_db, init_db
from app.core.logging_config import get_logger, setup_logging

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifecycle manager.
    Startup: configure logging, create DB tables.
    Shutdown: close database connections.
    """
    setup_logging()
    settings = get_settings()
    logger.info(
        "starting_application",
        app_name=settings.app_name,
        version=settings.app_version,
        env=settings.app_env,
        dummy_mode=settings.dummy_mode,
    )

    # Initialize database tables
    await init_db()
    logger.info("database_initialized")

    yield

    # Cleanup
    await close_db()
    logger.info("application_shutdown_complete")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Backend pipeline that processes emails with PDF attachments "
            "through LLM analysis. Receives Gmail push notifications, "
            "extracts content, builds XML-structured prompts, and stores "
            "structured results."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # --- CORS ---
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if not settings.is_production else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # --- Routers ---
    from app.api.routes import router as routes_router
    from app.api.webhook import router as webhook_router

    app.include_router(webhook_router, prefix=settings.api_prefix)
    app.include_router(routes_router, prefix=settings.api_prefix)

    # --- Root Endpoint ---
    @app.get("/", tags=["Root"])
    async def root():
        """Service info and quick links."""
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "environment": settings.app_env,
            "dummy_mode": settings.dummy_mode,
            "docs": "/docs",
            "redoc": "/redoc",
            "health": f"{settings.api_prefix}/health",
            "endpoints": {
                "webhook": f"{settings.api_prefix}/gmail-webhook",
                "process_email": f"{settings.api_prefix}/process-email",
                "process_pdf": f"{settings.api_prefix}/process-pdf",
                "extract_pdf": f"{settings.api_prefix}/extract-pdf",
                "results": f"{settings.api_prefix}/results",
                "stats": f"{settings.api_prefix}/stats",
                "health": f"{settings.api_prefix}/health",
            },
        }

    return app


# Application instance
app = create_app()
