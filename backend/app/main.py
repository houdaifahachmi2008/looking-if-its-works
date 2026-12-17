import logging
import traceback

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import get_settings, validate_production
from .routers import admin, advertisements, auth, billing, contracts, dashboard, documents, organisation, vehicles
from .services.events import record_error

logging.basicConfig(level=logging.INFO)
settings = get_settings()
validate_production(settings)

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
    record_error("api", f"{type(exc).__name__}: {exc}", getattr(request.state, "org_id", None),
                 {"path": request.url.path, "trace": traceback.format_exc()[-3000:]})
    return JSONResponse({"detail": "internal_error"}, status_code=500)


for r in (auth, organisation, vehicles, documents, advertisements, contracts, dashboard, billing, admin):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    from sqlalchemy import text
    from .db import new_session
    with new_session() as db:
        db.execute(text("SELECT 1"))
    from .services.text_extraction import ocr_available
    return {"status": "ok", "ai_configured": settings.ai_enabled, "ocr_available": ocr_available(),
            "stripe_configured": settings.stripe_enabled, "storage": settings.storage_backend,
            "processing_mode": settings.processing_mode}
