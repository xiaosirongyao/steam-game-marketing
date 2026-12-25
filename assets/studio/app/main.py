from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import PROJECT_ROOT, settings
from app.db import init_db
from app.routers import api, web, connect
from app.security import SESSION_COOKIE, verify_session
from app.services.scheduler import start_scheduler, stop_scheduler
from app.services.state import is_paused
from app.utils import utcnow

settings.ensure_dirs()

PUBLIC_PREFIXES = (
    "/login",
    "/static",
    "/healthz",
    "/favicon.ico",
)


def _configure_logging() -> None:
    log_dir = PROJECT_ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    try:
        from logging.handlers import RotatingFileHandler

        handlers.append(
            RotatingFileHandler(
                log_dir / "app.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
            )
        )
    except OSError:
        pass
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
        force=False,
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _configure_logging()
    settings.ensure_dirs()
    init_db()
    if settings.run_scheduler and settings.env.lower() != "test":
        start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=list({*settings.trusted_host_list, "testserver", "app", "localhost", "127.0.0.1"}),
)

app.mount("/static", StaticFiles(directory=str(PROJECT_ROOT / "app" / "static")), name="static")
app.mount("/media", StaticFiles(directory=str(settings.outputs_path)), name="media")


@app.middleware("http")
async def security_and_auth(request: Request, call_next):
    path = request.url.path
    if not path.startswith("/api/") and path not in ("/login","/logout","/login/ticket","/healthz","/healthz/live","/favicon.ico") and not path.startswith("/static/"):
        if verify_session(request.cookies.get(SESSION_COOKIE)) is None:
            return RedirectResponse(url=f"/login?next={path}", status_code=303)
    response = await call_next(request)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "media-src 'self'; script-src 'self'; form-action 'self'; frame-ancestors 'none'"
    )
    if settings.env.lower() != "demo":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


@app.get("/healthz/live", include_in_schema=False)
def live():
    from app.db import SessionLocal

    db = SessionLocal()
    try:
        return {"ok": True, "paused": is_paused(db), "time": utcnow().isoformat()}
    finally:
        db.close()


app.include_router(connect.router)
app.include_router(web.router)
app.include_router(api.router)
