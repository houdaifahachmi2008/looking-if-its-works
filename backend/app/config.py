"""Application settings. All secrets come from environment variables; nothing is hard-coded."""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"  # development | test | production
    app_name: str = "AutoCheck AI"
    frontend_url: str = "http://localhost:3000"
    api_url: str = "http://localhost:8000"

    # Database (any PostgreSQL 14+, e.g. a Supabase project connection string)
    database_url: str = "postgresql+psycopg://autocheck:autocheck@localhost:5432/autocheck"

    # Auth
    jwt_secret: str = Field(default="dev-only-change-me-dev-only-change-me", min_length=32)  # = DEFAULT_JWT_SECRET
    jwt_ttl_minutes: int = 60 * 12
    session_cookie_name: str = "ac_session"
    cookie_secure: bool = False
    require_email_verification: bool = True

    # Storage: "local" (filesystem, dev) or "supabase" (private bucket + signed URLs)
    storage_backend: str = "local"
    local_storage_path: str = "./storage"
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_bucket: str = "vehicle-documents"

    # Uploads
    max_upload_mb: int = 20
    max_pdf_pages: int = 40

    # AI (Anthropic Claude). If no key is configured the app uses the deterministic
    # rule-based extractor and labels the results accordingly.
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: str = "medium"
    ai_redact_pii: bool = True
    ai_enable_fallbacks: bool = True

    # OCR
    tesseract_cmd: str = "tesseract"
    ocr_languages: str = "nld+fra+eng"

    # Background processing: inline (synchronous, used in tests) or worker (DB-polled queue)
    processing_mode: str = "worker"

    # Stripe
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""

    # Email (SMTP). If smtp_host is empty, emails are written to the dev outbox log.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "AutoCheck AI <no-reply@autocheck.local>"

    # GDPR / retention
    document_retention_days_after_sale: int = 365 * 7
    trial_days: int = 14

    # Platform admins bootstrapped by email (comma-separated); granted only after e-mail verification
    platform_admin_emails: str = ""

    # Number of trusted proxy hops whose X-Forwarded-For entries are believed. 0 = use the TCP peer address.
    # IMPORTANT: a self-hosted `next start` forwards X-Forwarded-For unchanged (it does not append the client IP),
    # so the header is only trustworthy when an edge in front of Next sets it: Vercel (overwrites it with the
    # real client IP) -> 1; nginx/load balancer appending $remote_addr in front of Next -> 1. Used for rate
    # limiting and audit IPs. Per-account login lockout does not depend on this.
    trusted_proxy_hops: int = 0
    # Shared rate-limit store for multi-instance deployments (e.g. redis://localhost:6379/0). Empty = in-process.
    redis_url: str = ""
    db_pool_size: int = 5
    db_max_overflow: int = 5

    @property
    def ai_enabled(self) -> bool:
        return bool(self.anthropic_api_key)

    @property
    def stripe_enabled(self) -> bool:
        return bool(self.stripe_secret_key)


DEFAULT_JWT_SECRET = "dev-only-change-me-dev-only-change-me"


def validate_production(s: "Settings") -> None:
    """Refuse to run a production process with development defaults (AUD-12)."""
    if s.environment != "production":
        return
    problems = []
    if s.jwt_secret == DEFAULT_JWT_SECRET or "change-me" in s.jwt_secret or len(s.jwt_secret) < 32:
        problems.append("JWT_SECRET must be a unique random value of at least 32 characters")
    if not s.cookie_secure:
        problems.append("COOKIE_SECURE must be true (HTTPS only)")
    if not s.frontend_url.startswith("https://"):
        problems.append("FRONTEND_URL must use https://")
    if s.storage_backend == "local":
        problems.append("STORAGE_BACKEND=local is for development only (use supabase / object storage)")
    if s.processing_mode == "inline":
        problems.append("PROCESSING_MODE=inline is for tests only (run the worker)")
    if problems:
        raise RuntimeError("Insecure production configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
