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
    jwt_secret: str = Field(default="dev-only-change-me-dev-only-change-me", min_length=32)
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

    # Platform admins bootstrapped by email (comma-separated)
    platform_admin_emails: str = ""

    @property
    def ai_enabled(self) -> bool:
        return bool(self.anthropic_api_key)

    @property
    def stripe_enabled(self) -> bool:
        return bool(self.stripe_secret_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
