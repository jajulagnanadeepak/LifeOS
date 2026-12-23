"""LifeOS API entry point."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings, is_hosted
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.monitoring import init_monitoring
from app.middleware.request_context import RequestContextMiddleware
from app.services.reminder_scanner import run_scanner

settings = get_settings()
configure_logging()
init_monitoring()
log = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    stop = asyncio.Event()
    task = asyncio.create_task(run_scanner(stop)) if settings.reminder_scanner_enabled else None
    log.info("startup", environment=settings.environment)
    if is_hosted() and not settings.is_production:
        log.warning(
            "hosted_without_production_mode",
            environment=settings.environment,
            hint="Set ENVIRONMENT=production: API docs are public and cookies are not marked Secure.",
        )
    yield
    stop.set()
    if task:
        await task


def create_app() -> FastAPI:
    app = FastAPI(
        title=f"{settings.app_name} API",
        version="2.0.0",
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/api/docs",
        openapi_url=None if settings.is_production else "/api/openapi.json",
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )
    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
