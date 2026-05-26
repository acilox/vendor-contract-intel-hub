"""FastAPI application factory."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from starlette.middleware.sessions import SessionMiddleware
from starlette.staticfiles import StaticFiles
from structlog.contextvars import bind_contextvars, clear_contextvars

# Importing schemas triggers registration of bundled doc types.
import vci_hub.schemas  # noqa: F401
from vci_hub.api.routers import auth as auth_router
from vci_hub.api.routers import console as console_router
from vci_hub.api.routers import health as health_router
from vci_hub.api.routers import ingest as ingest_router
from vci_hub.api.templating import templates
from vci_hub.config import configure_logging, get_logger, get_settings
from vci_hub.db.session import get_engine

_log = get_logger("api")


@asynccontextmanager
async def _lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(level=settings.log_level, fmt=settings.log_format)
    try:
        get_engine()
    except Exception as exc:  # noqa: BLE001
        _log.warning("db_engine_unavailable_at_startup", error=str(exc))
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(level=settings.log_level, fmt=settings.log_format)

    app = FastAPI(
        title="Vendor & Contract Intelligence Hub",
        version="0.1.0",
        description=(
            "Document intelligence + decisioning platform. Mock-mode by default; set "
            "LLM_PROVIDER + the matching API key to flip on live extraction."
        ),
        lifespan=_lifespan,
    )
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret or "dev-session-secret",
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):  # type: ignore[override]
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        bind_contextvars(request_id=request_id, path=request.url.path, method=request.method)
        try:
            response: Response = await call_next(request)
            response.headers["x-request-id"] = request_id
            return response
        finally:
            clear_contextvars()

    try:
        app.mount(
            "/static",
            StaticFiles(directory=str(Path(__file__).parent / "static")),
            name="static",
        )
    except RuntimeError:  # pragma: no cover
        pass

    app.state.templates = templates

    app.include_router(health_router.router)
    app.include_router(auth_router.router)
    app.include_router(ingest_router.router)
    app.include_router(console_router.router)
    return app
