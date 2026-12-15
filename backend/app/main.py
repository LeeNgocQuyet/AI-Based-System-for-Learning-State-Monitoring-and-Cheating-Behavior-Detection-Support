from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings, validate_settings
from app.db.base import Base
from app.db.session import _db_url, engine

validate_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if _db_url.startswith("sqlite") and not _db_url.endswith("test-placeholder.db"):
        import app.models  # noqa: F401
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.2.0",
    lifespan=lifespan,
    description=(
        "Session/Event API for Group 3. Session creation starts monitoring immediately. "
        "Learner ownership, instructor grants, and AI service source permissions are enforced on the server."
    ),
    openapi_url=f"{settings.api_prefix}/openapi.json",
    docs_url=f"{settings.api_prefix}/docs",
    redoc_url=f"{settings.api_prefix}/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(api_router, prefix=settings.api_prefix)


@app.get("/health", tags=["System"])
def health_check():
    return {"status": "ok", "service": "session-event-api", "version": "1.2.0"}
