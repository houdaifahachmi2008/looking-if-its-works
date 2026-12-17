import logging
import traceback

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import get_settings, validate_production
from .monitoring import capture_exception, init_monitoring
from .routers import admin, advertisements, auth, billing, contracts, dashboard, documents, organisation, vehicles
from .services.events import record_error

logging.basicConfig(level=logging.INFO)
settings = get_settings()
validate_production(settings)
init_monitoring("api")

app = FastAPI(title="AutoCheck AI API", version="1.0.0",
              docs_url="/api/docs" if settings.environment != "production" else None, openapi_url="/api/openapi.json")

app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_url], allow_credentials=True,
                   allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
                   allow_headers=["Content-Type", "Authorization", "X-Organisation-Id", "X-AutoCheck-Client"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if settings.cookie_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    return response


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse({"detail": "validation_error",
                         "errors": [{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]}, status_code=422)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    capture_exception(exc, organisation=getattr(request.state, "org_id", None), path=request.url.path)
    record_error("api", f"{type(exc).__name__}: {exc}", getattr(request.state, "org_id", None),
                 {"path": request.url.path, "trace": traceback.format_exc()[-3000:]}, report=False)
    return JSONResponse({"detail": "internal_error"}, status_code=500)


class BodySizeLimit:
    """Refuse request bodies over MAX_REQUEST_MB (AUD-34): immediately when Content-Length says so, otherwise
    while streaming (chunked bodies through a proxy), before the whole body is buffered. A reverse proxy
    should enforce the same limit (nginx client_max_body_size)."""

    def __init__(self, app, max_bytes: int):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        length = headers.get(b"content-length", b"")
        if length.isdigit() and int(length) > self.max_bytes:
            return await JSONResponse({"detail": "request_too_large"}, status_code=413)(scope, receive, send)
        state = {"n": 0, "refused": False}

        async def limited_receive():
            if state["refused"]:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                state["n"] += len(message.get("body", b""))
                if state["n"] > self.max_bytes:
                    # Answer 413 ourselves and tell the app the client went away; whatever the app still
                    # tries to send (e.g. a 400 "error parsing the body") is dropped.
                    state["refused"] = True
                    await JSONResponse({"detail": "request_too_large"}, status_code=413)(scope, receive, send)
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message):
            if not state["refused"]:
                await send(message)
        try:
            await self.app(scope, limited_receive, guarded_send)
        except Exception:
            if not state["refused"]:
                raise


app.add_middleware(BodySizeLimit, max_bytes=settings.max_request_mb * 1024 * 1024)

for r in (auth, organisation, vehicles, documents, advertisements, contracts, dashboard, billing, admin):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    """Public liveness/readiness check: only says whether the API can reach its database (AUD-33).
    Configuration details are in GET /api/admin/health (platform admins)."""
    from sqlalchemy import text
    from .db import new_session
    with new_session() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/health/queue")
def health_queue():
    """For the external uptime monitor: 503 when documents wait longer than ALERT_QUEUE_MINUTES (worker down)."""
    from .db import system_session
    from .monitoring import oldest_queued_job_age_minutes
    with system_session() as db:
        age = oldest_queued_job_age_minutes(db)
    if age is not None and age > settings.alert_queue_minutes:
        return JSONResponse({"status": "queue_stalled"}, status_code=503)
    return {"status": "ok"}


class ClientError(BaseModel):
    message: str = Field(max_length=2000)
    source: str | None = Field(default=None, max_length=300)   # page path, no query string
    digest: str | None = Field(default=None, max_length=100)   # Next.js error digest
    stack: str | None = Field(default=None, max_length=4000)


@app.post("/api/client-errors", status_code=202)
def client_error(body: ClientError, request: Request):
    """Browser errors from the web app (window.onerror / React error boundary) -> error_logs + Sentry."""
    from .monitoring import _mask
    from .ratelimit import limit
    limit(request, "client_errors", 30, 600)
    record_error("frontend", _mask(body.message), None,
                 {"page": (body.source or "").split("?")[0][:300], "digest": body.digest,
                  "stack": _mask(body.stack or "")[:4000]})
    return {"ok": True}
