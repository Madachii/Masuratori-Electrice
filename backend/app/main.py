"""FastAPI application."""

from __future__ import annotations

import math
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Request, Response, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .auth import (
    SESSION_COOKIE_NAME,
    create_session_token,
    extract_token,
    make_auth_dependency,
    verify_password,
    verify_session_token,
)
from .config import Settings, settings
from .db import Base, engine
from .migrations import upgrade_schema
from .routers import counters, measurements


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(engine)
    upgrade_schema(engine)
    yield


def _sanitize_validation_errors(obj: Any) -> Any:
    if isinstance(obj, float) and not math.isfinite(obj):
        return str(obj)
    if isinstance(obj, dict):
        return {k: _sanitize_validation_errors(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_validation_errors(v) for v in obj]
    return obj


def create_app(app_settings: Settings = settings) -> FastAPI:
    configured_hash = app_settings.api_password_hash.strip()
    require_auth = make_auth_dependency(configured_hash)

    application = FastAPI(
        title="Masuratori Electrice",
        lifespan=lifespan,
        docs_url="/docs" if app_settings.enable_docs else None,
        redoc_url="/redoc" if app_settings.enable_docs else None,
        openapi_url="/openapi.json" if app_settings.enable_docs else None,
    )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": jsonable_encoder(_sanitize_validation_errors(exc.errors()))},
        )

    if app_settings.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=app_settings.cors_origins,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    auth_deps = [Depends(require_auth)]
    application.include_router(counters.router, dependencies=auth_deps)
    application.include_router(measurements.router, dependencies=auth_deps)

    @application.post("/api/auth/session", tags=["auth"])
    def create_session(
        response: Response,
        authorization: Annotated[str | None, Header()] = None,
        x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    ) -> dict[str, str]:
        if not configured_hash:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="API authentication is not configured",
            )
        candidate = extract_token(authorization, x_api_key)
        if candidate is None or not verify_password(candidate, configured_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unauthorized",
                headers={"WWW-Authenticate": "Bearer"},
            )
        token = create_session_token(configured_hash)
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=token,
            httponly=True,
            secure=True,
            samesite="strict",
            path="/",
        )
        return {"status": "ok"}

    @application.get("/api/auth/check", tags=["auth"])
    def check_session(
        session_cookie: Annotated[
            str | None, Cookie(alias=SESSION_COOKIE_NAME)
        ] = None,
    ) -> dict[str, str]:
        if not configured_hash or not verify_session_token(
            session_cookie, configured_hash
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unauthorized",
            )
        return {"status": "ok"}

    @application.get("/api/health", tags=["health"], dependencies=auth_deps)
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
