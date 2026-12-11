import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.config import get_settings
from app.core.logging import configure_logging
from app.core.rate_limit import check_rate_limit
from app.workers.dispatcher import dispatch_pending
from app.workers.jobs.file_cleanup import run_cleanup_sweep
from app.workers.reconciliation import reconcile_stale_jobs

settings = get_settings()
configure_logging("DEBUG" if settings.environment == "development" else "INFO")
logger = logging.getLogger("omnimodel.outbox")
request_logger = logging.getLogger("omnimodel.request")

# A general per-client budget protects every endpoint from abusive traffic; the much tighter
# auth-only budget specifically slows credential-stuffing / brute-force login attempts, which a
# general-purpose limit is too loose to catch (see docs/backend/09-implementation-roadmap.md
# Phase 2.10 "rate limiting").
GENERAL_RATE_LIMIT = (120, 60)  # 120 requests / 60s per client
AUTH_RATE_LIMIT = (10, 60)  # 10 requests / 60s per client, on /api/v1/auth/login and /register
# A real bug found live during Phase 2.10's regression pass: the strict auth budget above must
# NOT also apply to /auth/refresh. Refresh is an automatic, silent, frequent call the frontend
# fires once per app bootstrap (and once per open tab) -- not a user-initiated credential attempt
# -- so sharing the login/register budget with it meant a handful of page reloads or a couple of
# open tabs could spuriously rate-limit (and effectively log out) a legitimate user. Refresh gets
# the same generous budget as everything else instead; only the real brute-force targets
# (login/register) get the tight one.
STRICT_AUTH_PATHS = ("/api/v1/auth/login", "/api/v1/auth/register")

DISPATCH_INTERVAL_SECONDS = 1
RECONCILE_INTERVAL_SECONDS = 30
CLEANUP_INTERVAL_SECONDS = 15
# Phase 2.4 fix: run_cleanup_sweep() (file_cleanup.py) previously had no caller anywhere in the
# running app — a tombstone row was created on every delete but never actually swept, so a
# "deleted" dataset/document's physical file was never removed. Same bug class as the missing
# outbox dispatcher found in Phase 2.1. Folded into this same loop rather than a separate process,
# for the same reason the outbox dispatcher is in-process (see docstring below).


async def _outbox_dispatch_loop() -> None:
    """Background loop so an enqueued job doesn't sit in the outbox forever — see
    docs/backend/05-job-execution-and-state-machine.md §5.7-§5.8. Runs in-process rather
    than as a separate service: Phase 2.1's job volume doesn't yet justify a dedicated
    dispatcher container, and this keeps the outbox table as the single source of truth
    regardless of which process drains it."""
    reconcile_counter = 0
    cleanup_counter = 0
    while True:
        try:
            await asyncio.to_thread(dispatch_pending)
            reconcile_counter += 1
            cleanup_counter += 1
            if reconcile_counter * DISPATCH_INTERVAL_SECONDS >= RECONCILE_INTERVAL_SECONDS:
                reconcile_counter = 0
                await asyncio.to_thread(reconcile_stale_jobs)
            if cleanup_counter * DISPATCH_INTERVAL_SECONDS >= CLEANUP_INTERVAL_SECONDS:
                cleanup_counter = 0
                await asyncio.to_thread(run_cleanup_sweep)
        except Exception:  # noqa: BLE001 — a transient DB/Redis hiccup must not kill the loop
            logger.exception("outbox dispatch loop iteration failed")
        await asyncio.sleep(DISPATCH_INTERVAL_SECONDS)


@asynccontextmanager
async def _lifespan(app: FastAPI):
    task = asyncio.create_task(_outbox_dispatch_loop()) if settings.enable_outbox_dispatcher else None
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


def create_app() -> FastAPI:
    # CORS lockdown: a production deployment must name its real origin(s) explicitly. A wildcard
    # paired with allow_credentials=True is also rejected by browsers themselves, but failing
    # loudly at startup catches the misconfiguration before it ever reaches a browser.
    if settings.environment == "production" and (
        not settings.cors_origin_list or "*" in settings.cors_origin_list
    ):
        raise RuntimeError(
            "CORS_ORIGINS must list the real deployment origin(s) explicitly when "
            "ENVIRONMENT=production -- refusing to start with an empty or wildcard origin list."
        )

    app = FastAPI(title="OmniModel API", version="2.1.0", lifespan=_lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        client_host = request.client.host if request.client else "unknown"

        if settings.enable_rate_limiting:
            is_strict_auth_path = request.url.path in STRICT_AUTH_PATHS
            limit, window = AUTH_RATE_LIMIT if is_strict_auth_path else GENERAL_RATE_LIMIT
            rate_key = f"{'auth' if is_strict_auth_path else 'general'}:{client_host}"
            if not check_rate_limit(rate_key, limit, window):
                headers = {"X-Request-Id": request_id, "Retry-After": str(window)}
                # This response is returned before Starlette's CORSMiddleware runs (this
                # middleware is the outer layer, added after it), so it would otherwise reach
                # the browser with no Access-Control-Allow-Origin header at all -- which the
                # browser then reports as a generic CORS failure, masking the real 429. Echo the
                # same origin-allow decision CORSMiddleware would have made.
                origin = request.headers.get("origin")
                if origin and origin in settings.cors_origin_list:
                    headers["Access-Control-Allow-Origin"] = origin
                    headers["Access-Control-Allow-Credentials"] = "true"
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests", "code": "rate_limited"},
                    headers=headers,
                )

        start = time.monotonic()
        try:
            response = await call_next(request)
        except Exception:
            request_logger.exception(
                "request failed",
                extra={"request_id": request_id, "method": request.method, "path": request.url.path},
            )
            raise
        duration_ms = round((time.monotonic() - start) * 1000, 2)
        response.headers["X-Request-Id"] = request_id
        request_logger.info(
            "request completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
                "client": client_host,
            },
        )
        return response

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        if isinstance(exc.detail, dict) and "code" in exc.detail:
            content = {"detail": exc.detail.get("detail", "error"), "code": exc.detail["code"]}
        else:
            message = str(exc.detail)
            content = {"detail": message, "code": message.lower().replace(" ", "_")[:64]}
        return JSONResponse(status_code=exc.status_code, content=content, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": "Validation error", "code": "validation_error", "errors": exc.errors()},
        )

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    app.include_router(api_router)
    return app


app = create_app()
