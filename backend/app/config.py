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

    # AI (Anthropic Claude or OpenAI GPT-4o). If no key is configured the app uses the deterministic
    # rule-based extractor and labels the results accordingly.
    ai_provider: str = "auto"  # auto | anthropic | openai
    anthropic_api_key: str = ""
    # Pinned explicitly: the SDK would otherwise follow an ANTHROPIC_BASE_URL variable from the environment and
    # could silently send documents to another endpoint (AUD-41).
    anthropic_base_url: str = "https://api.anthropic.com"
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: str = "medium"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    ai_redact_pii: bool = True
    ai_enable_fallbacks: bool = True
    # Page images of scans are sent to the AI only after personal data has been blacked out (OCR-located).
    # If redaction cannot run (no OCR), images are not sent at all. false = never send images.
    ai_send_page_images: bool = True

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

    # Billing: write access continues this many days after a failed payment (Stripe keeps retrying)
    payment_grace_days: int = 7

    # GDPR / retention
    document_retention_days_after_sale: int = 365 * 7
    export_tmp_dir: str = ""            # where GDPR export ZIPs are assembled (needs free disk = largest export)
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
    # Requests larger than this are refused before the body is read (uploads are limited to MAX_UPLOAD_MB)
    max_request_mb: int = 25

    # Error monitoring (Sentry). Empty DSN = off (errors still go to the error_logs table).
    sentry_dsn: str = ""
    sentry_environment: str = ""        # defaults to ENVIRONMENT
    sentry_traces_sample_rate: float = 0.0
    release: str = ""                   # e.g. the git commit, shown in Sentry
    # Alerting (see app/monitoring.py)
    alert_emails: str = ""              # comma-separated on-call addresses
    alert_queue_minutes: int = 10
    alert_failed_jobs_per_hour: int = 10
    alert_errors_per_15min: int = 20
    alert_cooldown_minutes: int = 60
    maintenance_interval_seconds: int = 300  # worker runs maintenance + alert checks this often

    # Pilot mode: self-registration requires a pilot sign-up code; new organisations become pilot accounts
    pilot_mode: bool = False
    pilot_signup_codes: str = ""        # comma-separated "CODE=Label" pairs, e.g. "GENT-7Q2X=Garage A Gent"
    pilot_duration_days: int = 90

    @property
    def active_ai_provider(self) -> str | None:
        if self.ai_provider == "anthropic":
            return "anthropic" if self.anthropic_api_key else None
        if self.ai_provider == "openai":
            return "openai" if self.openai_api_key else None
        if self.anthropic_api_key:
            return "anthropic"
        if self.openai_api_key:
            return "openai"
        return None

    @property
    def ai_enabled(self) -> bool:
        return self.active_ai_provider is not None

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
    if "api.anthropic.com" not in s.anthropic_base_url:
        problems.append("ANTHROPIC_BASE_URL must point to https://api.anthropic.com in production")
    if s.openai_api_key and "api.openai.com" not in s.openai_base_url:
        problems.append("OPENAI_BASE_URL must point to https://api.openai.com/v1 in production")
    if s.processing_mode == "inline":
        problems.append("PROCESSING_MODE=inline is for tests only (run the worker)")
    if problems:
        raise RuntimeError("Insecure production configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
