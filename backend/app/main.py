"""FastAPI application entrypoint for Sentinel."""

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api import api_router
from backend.app.core.config import get_settings
from backend.app.core.exceptions import (
    NotFoundError,
    SentinelError,
    http_error_handler,
    sentinel_error_handler,
    validation_error_handler,
)
from backend.app.core.logging import configure_logging
from backend.app.database.init_db import init_database

settings = get_settings()
logger = configure_logging(settings.log_level)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize database schema, default policies, and sample dataset on startup."""
    logger.info("Initializing Sentinel database and policy engine...")
    init_database(seed_samples=settings.auto_seed_sample_data)
    logger.info("Sentinel ready.")
    yield


def create_app() -> FastAPI:
    """Application factory for Sentinel."""
    app = FastAPI(
        title="Sentinel — AI Voice Agent Safety & Invariant Verification",
        version="1.0.0",
        description="Continuous safety policy auditing and invariant verification for autonomous voice agents.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.add_exception_handler(SentinelError, sentinel_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(HTTPException, http_error_handler)

    app.include_router(api_router)

    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if frontend_dist.exists():
        assets_dir = frontend_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise NotFoundError("Endpoint", f"/{full_path}")
            dist_root = frontend_dist.resolve()
            candidate = (frontend_dist / full_path).resolve()
            if full_path and candidate.is_relative_to(dist_root) and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(frontend_dist / "index.html"))

    return app


app = create_app()
