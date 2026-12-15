"""FastAPI entrypoint for Timemap (Medhavat Technologies)."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.middleware import LicenseVerificationMiddleware
from app.db.session import get_engine


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    engine = get_engine()
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.APP_NAME,
        description="Timemap Enterprise Timesheet, Leave & Subscription API (Medhavat Technologies)",
        version="0.1.0",
        lifespan=lifespan,
    )

    application.add_middleware(LicenseVerificationMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/health", tags=["Health"])
    async def root_health() -> dict[str, str]:
        return {"status": "ok", "service": settings.APP_NAME}

    application.include_router(api_v1_router)
    return application


app = create_app()
