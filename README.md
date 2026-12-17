# AutoCheck AI

Multi-tenant SaaS for Belgian used-car dealers: vehicle inventory, document upload with OCR and data extraction, cross-checks between documents, an advertisement checker, a Belgian compliance checklist, sales-contract drafts, PDF vehicle files, subscriptions and a platform admin panel. UI in Dutch, French and English.

> **AutoCheck AI is an administrative assistance tool, not legal advice.** Consistency between documents does not prove that a mileage is genuine, and no result certifies that a sale is legally compliant. Every compliance rule and contract template ships with the status `pending_legal_review`. **A qualified Belgian legal professional must review them before commercial release.**

---

## 1. Project structure

```
backend/                     FastAPI + SQLAlchemy 2 + Alembic (Python 3.12+)
  app/
    main.py                  App, CORS, security headers, error logging, /api/health
    config.py                All settings from environment variables
    db.py                    Engine, tenant context → Postgres RLS (app.current_org)
    models.py                21 tables (organisations, vehicles, documents, fields, findings, rules, …)
    deps.py                  Auth, org membership, roles, server-side plan/feature/quota enforcement
    security.py              bcrypt, JWT (httpOnly cookie or Bearer), hashed one-time tokens
    routers/                 auth, organisation (+GDPR), vehicles, documents, advertisements,
                             contracts, dashboard, billing (Stripe), admin
    services/
      files.py               Upload validation (magic bytes, size, PDF active content/encryption, image re-encode)
      text_extraction.py     PDF text layer + Tesseract OCR (nld/fra/eng), quality score
      rule_extractor.py      Deterministic classifier/extractor ("rules-v1") + prompt-injection detection
      ai_extractor.py        Claude structured extraction (used only when ANTHROPIC_API_KEY is set)
      pii.py                 Redacts e-mail/IBAN/national number/phone before text goes to the AI provider
      pipeline.py            Job queue (ai_analyses table), grounding check, vehicle analysis
      crosscheck.py          Cross-document checks (VIN, plate, mileage chronology, inspection expiry, …)
      compliance_engine.py   Versioned, data-driven Belgian rule evaluation (met / not met / cannot verify)
      ad_checker.py          Advertisement checks + template / AI rewrite
      pdf.py                 Vehicle report and contract PDFs (ReportLab)
      billing.py             Stripe checkout, portal, idempotent webhook handling
      storage.py             Local filesystem or Supabase Storage (private bucket)
    compliance_seed.py       12 Belgian rules with cited sources (pending legal review)
    contract_templates_seed.py  NL/FR/EN factual contract templates (pending legal review)
    worker.py                Background worker:  python -m app.worker
    maintenance.py           Stale-job requeue + retention:  python -m app.maintenance
  alembic/versions/          0001 schema · 0002 RLS policies + plans · 0003 rules + templates
  tests/                     48 pytest tests using SYNTHETIC documents only
frontend/                    Next.js 16 (App Router) + React 19 + TypeScript + Tailwind 4 + Radix/shadcn-style UI
  app/(auth)/                login, register, verify-email, forgot/reset password, accept-invite
  app/(app)/                 dashboard, vehicles (list/new/[id]), documents, inspections, ads,
                             contracts (+ editor), reports, settings, subscription, admin
  components/                UI kit, app shell, vehicle tabs, domain components
  lib/                       API client, session/i18n, NL/FR/EN dictionary, types
```

The browser only talks to the Next.js server. The server proxies `/api/*` to the backend, so no API keys ever reach frontend code.

## 1b. Quick start with Docker (local test only)

Install Docker Desktop, then double-click `START.bat` (Windows) or run `./start-mac-linux.sh`. This runs
`docker compose up -d --build` (PostgreSQL, API, worker, website) and opens http://localhost:3000. Stop with
`STOP.bat` / `docker compose stop`. The setup uses fixed local passwords, does not send e-mails
(`REQUIRE_EMAIL_VERIFICATION=false`) and must not be used for production or real customer data. Optional AI keys
go in a `.env` file next to `docker-compose.yml` (`ANTHROPIC_API_KEY=` / `OPENAI_API_KEY=`). Plain-language guide:
`LEES MIJ - STARTEN.txt`.

## 2. Installation

Requirements: Python 3.12+, Node 20+, PostgreSQL 14+ (local or Supabase), and Tesseract with the `nld`, `fra` and `eng` language packs.

```bash
# system packages (Debian/Ubuntu)
sudo apt-get install -y postgresql tesseract-ocr tesseract-ocr-nld tesseract-ocr-fra tesseract-ocr-eng

# backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then edit

# frontend
cd ../frontend
npm install
cp .env.example .env.local
```

## 3. Environment variables

- Backend: see `backend/.env.example`. It documents every variable: database, JWT, storage, Anthropic (incl. `ANTHROPIC_BASE_URL`, `AI_SEND_PAGE_IMAGES`), OCR, processing mode, Stripe, payment grace, SMTP, retention, export temp dir, request size limit, platform admins, Sentry, alerting and pilot mode.
- Frontend: `frontend/.env.example` holds only `API_URL`, the backend URL used by the server-side proxy.
  **`API_URL` is read when `next build` runs** (it is baked into the rewrite rules), so set it before building,
  not only at runtime.

Secrets (`JWT_SECRET`, `ANTHROPIC_API_KEY`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `SUPABASE_SERVICE_ROLE_KEY`, SMTP password) belong only in the backend environment.

## 4. Database setup

```bash
# local PostgreSQL
sudo -u postgres psql -c "CREATE ROLE autocheck LOGIN PASSWORD 'autocheck';"
sudo -u postgres psql -c "CREATE DATABASE autocheck OWNER autocheck;"
sudo -u postgres psql -c "CREATE DATABASE autocheck_test OWNER autocheck;"   # for tests

cd backend && alembic upgrade head
```

The migrations create the schema and enable row-level security with `FORCE ROW LEVEL SECURITY` on every tenant table. They also seed the three plans (Starter €49 / 15 vehicles, Professional €99 / 75, Premium €149 / 200), the compliance rules and the contract templates.

**Supabase:** set `DATABASE_URL` to the project's Postgres connection string (`postgresql+psycopg://…`). Use a dedicated database role that is not `postgres`/superuser and does not have `BYPASSRLS`; otherwise RLS is not enforced for the API. For storage, create a private bucket (default `vehicle-documents`) and set `STORAGE_BACKEND=supabase`, `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`. Authentication is handled by the backend itself (see "Deviations" below), not by Supabase Auth.

## 5. Development

```bash
# terminal 1 – API
cd backend && uvicorn app.main:app --reload --port 8000
# terminal 2 – background worker (document processing, analyses)
cd backend && python -m app.worker
# terminal 3 – web
cd frontend && npm run dev        # http://localhost:3000
```

Without SMTP configured, verification, reset and invitation emails are appended to `backend/dev_outbox.log`. Open the link from there. To become a platform admin, add your email to `PLATFORM_ADMIN_EMAILS` before registering or logging in.

## 6. Testing

```bash
cd backend && python -m pytest tests           # uses DATABASE_URL …/autocheck_test (recreated per run)
cd frontend && npx tsc --noEmit && npm run build
```

The backend suite covers (see `docs/AUDIT_REPORT.md` for the pre-launch audit and its tests):

- registration, verification, login, password reset and token revocation
- tenant isolation at both API and RLS level, and role permissions
- upload validation: malicious PDFs, bad file types, duplicates, versioning
- OCR of scanned synthetic images, rule extraction, prompt-injection documents
- grounding, and Claude extraction with a mocked client (refusal, PII redaction)
- cross-checks and compliance rules, the never-silently-overwrite rule for confirmed vehicle data
- the ad checker, contracts and PDF reports
- Stripe webhook signature and idempotency, server-side plan limits and feature gates
- admin access and rule versioning, GDPR export and deletion
- audit regressions: a cross-tenant sweep over every id-taking route, CSRF, token tampering, malicious PDF
  variants, Stripe plan changes / cancellation / out-of-order and concurrent duplicate webhooks, concurrent
  cross-checks, worker resilience, rate limiting, production config validation
- OCR accuracy on degraded synthetic scans (`pytest tests/test_ocr_accuracy.py -s` prints the table)
- the exact Claude request produced by the real SDK, captured with a mock HTTP transport (not a live call)
- pilot preparation (`test_pilot_prep.py`): logout/session revocation, pilot sign-up codes and limits, payment
  grace period, streaming GDPR export (bounded memory), alerting with cooldown, Sentry scrubbing against a local
  fake ingest server (SIMULATED), text and image redaction, body-size limit, minimal public health check

- synthetic dossier regressions (`test_synthetic_regressions.py`): one test per bug found by the dossier test

Synthetic dossier test (40 fictional, watermarked vehicle files run through the real API workflow on a LOCAL
instance; rule engine only so far): see [docs/SYNTHETIC_TEST_REPORT.md](docs/SYNTHETIC_TEST_REPORT.md) and
`backend/tests/synthetic_datasets/README.md`.

Live AI check (real, billed calls with synthetic documents; refuses to run without a key):
`cd backend && ANTHROPIC_API_KEY=… python -m scripts.live_ai_check --out live_ai_check.json`

Load test data: `DATABASE_URL=…/autocheck_perf python -m scripts.perf_seed --garages 25 --vehicles 300`
(synthetic; refuses to run unless the database name contains `perf` or `test`).

All test documents are generated synthetically (`tests/synthetic_docs.py`). Do not use real customer documents without authorisation and a data-protection basis.

## 7. Deployment

- **Frontend → Vercel:** set the project root to `frontend/` and set `API_URL` to the public backend URL.
- **Backend → any container/VM host** (Fly.io, Render, Railway, Cloud Run, a VM, …):
  - Run `uvicorn app.main:app --host 0.0.0.0 --port 8000` behind HTTPS.
  - Set `ENVIRONMENT=production`, `COOKIE_SECURE=true`, a strong `JWT_SECRET` and `FRONTEND_URL`.
    With `ENVIRONMENT=production` the API and worker refuse to start on an unsafe configuration
    (default/short secret, insecure cookie, non-https URL, local storage, inline processing).
  - Run the API with several processes, e.g. `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4`
    (CPU-bound: one process served ~43 req/s, four ~108 req/s in the audit load test), and at least one
    `python -m app.worker` (more can run in parallel; jobs are claimed with `SKIP LOCKED`).
  - More than one API process/instance: set `REDIS_URL` so rate limits are shared, and size
    `DB_POOL_SIZE`/`DB_MAX_OVERFLOW` so processes x instances x (pool + overflow) stays below Postgres
    `max_connections` (or use PgBouncer in transaction mode).
  - Set `TRUSTED_PROXY_HOPS` to the number of proxies that *append* to `X-Forwarded-For` (Vercel: 1).
    Self-hosted `next start` does **not** append the client IP; put nginx/a load balancer in front of it
    or rate limiting by IP can be bypassed with a forged header (per-account login lockout still applies).
  - Backups: enable daily backups + point-in-time recovery (Supabase Pro PITR or `pg_basebackup` + WAL
    archiving), back up the storage bucket separately, and test a restore before launch.
  - Monitoring: set `SENTRY_DSN` (EU project) on API and worker; browser errors reach Sentry through the API
    (`POST /api/client-errors`), so no DSN is needed in the frontend. Personal data is scrubbed before
    sending (`app/monitoring.py`). The worker runs alert checks every `MAINTENANCE_INTERVAL_SECONDS`
    (queue stalled, failing jobs, error spike → Sentry + `ALERT_EMAILS`). Point an external uptime monitor
    at `GET /api/health` and `GET /api/health/queue` (503 when jobs wait > `ALERT_QUEUE_MINUTES`, i.e. the
    worker is down). Admin → Pilot shows a health summary.
  - Reverse proxy: limit request bodies to `MAX_REQUEST_MB` (nginx `client_max_body_size 25m`).
  - GDPR exports are assembled on disk in `EXPORT_TMP_DIR`; give it as much free space as the largest
    organisation's files.
  - Run `alembic upgrade head` on every release.
  - Install Tesseract with nld/fra/eng in the image.
- **Worker:** a second process running `python -m app.worker`, with the same image and environment.
- **Cron:** `python -m app.maintenance` hourly. It requeues stale jobs and applies the retention policy.
- **Stripe:**
  1. Create three recurring Prices.
  2. Enter each Price ID on its plan in Admin → Plans.
  3. Set `STRIPE_SECRET_KEY`.
  4. Add a webhook to `https://<backend>/api/billing/webhook` for `checkout.session.completed`, `customer.subscription.*` and `invoice.payment_failed`/`invoice.paid`.
  5. Set `STRIPE_WEBHOOK_SECRET`.
- **Email:** set the `SMTP_*` variables (for example a Brevo, Postmark or SES SMTP relay).
- **AI:** set `ANTHROPIC_API_KEY`. The default model is `claude-opus-5-5` (`ANTHROPIC_MODEL`). Check your data-processing agreement with the provider before sending dealership documents. PII redaction (text and page images) is on by default. **Run `python -m scripts.live_ai_check` with the real key before go-live** — see `docs/AI_INTEGRATION.md` for what is sent and what has (not) been tested.
- **Private pilot:** `PILOT_MODE=true` + `PILOT_SIGNUP_CODES="CODE=Dealership,..."`. Sign-up then needs a code (one organisation per code); the organisation gets the `pilot` plan (50 vehicles, 5 users, 400 AI calls/month, no billing) until `PILOT_DURATION_DAYS` after sign-up, then becomes read-only. Admin → Organisations can make an existing organisation a pilot or end a pilot; Admin → Pilot shows usage per pilot. Guides: `docs/PILOT_ONBOARDING.md` (dealer staff) and `docs/PRODUCTION_CHECKLIST.md`.

## 8. Verified functional (tested locally)

All of the following was exercised by the automated tests and/or a headless-browser walkthrough of the production build. That walkthrough covered register → email-verify link → login → create vehicle → upload three synthetic PDFs → OCR/extraction → cross-check and compliance findings → dashboard → every app page → admin panel.

- Multi-tenant organisations with owner/admin/employee roles, invitations, Postgres RLS isolation and an audit log
- Auth: registration, email verification, login/logout with server-side session revocation, logout-all, password reset and change, httpOnly cookie plus a CSRF header check
- Vehicle inventory: CRUD, search and filters, statuses, archive, delete
- Document handling:
  - upload with strict validation, versioning and duplicate detection
  - type classification with a manual override
  - preview (sandboxed) and download
- Text extraction from PDF text layers and Tesseract OCR for scans. Deterministic field extraction ("rules-v1") with confidence, page and source.
- Human review of extracted values (confirm, correct, reject). Applying a value to the vehicle record never silently overwrites confirmed data: that requires an explicit force.
- Cross-checks:
  - VIN, plate and other field conflicts; mileage chronology; current mileage vs Car-Pass
  - inspection validity, duplicates, unreadable documents
  - embedded prompt-injection text
- Belgian compliance checklist from versioned, data-driven rules with cited legal sources and a review status. Each outcome is "met", "not met" or "cannot verify".
- Advertisement checker (against vehicle data and documents), with a template-based improved text. Nothing is ever published anywhere.
- Sales-contract drafts (NL/FR/EN): factual data only. The warranty is deliberately left for the dealer to fill in. The editor shows live checks, a finalise lock and a PDF with a draft notice.
- PDF vehicle report (NL/FR/EN) with the disclaimer
- Dashboard with live statistics and charts, notifications
- Subscription limits and features enforced server-side (vehicles, members, monthly analyses, features); 14-day Professional trial
- Platform admin:
  - organisations, users (enable/disable), manual subscription changes
  - plans CRUD, including Stripe price IDs
  - rule versioning with history; usage, AI, error and activity logs
  - no access to dealership documents
- GDPR: ZIP export of all organisation data and files, organisation erasure, account erasure
- NL/FR/EN interface

## 9. Requires external access or further work

- **Anthropic Claude extraction:** fully implemented (structured outputs, effort setting, refusal handling and server-side fallback, PII redaction of text and images, untrusted-document framing, grounding) but tested only with a mocked client and a local fake server (SIMULATED), because no API key was available. The live check `backend/scripts/live_ai_check.py` has **not** been run. Without a key the deterministic `rules-v1` engine is used and labelled as such.
- **Stripe:** checkout, portal and webhook handling are implemented and unit-tested with signed synthetic events. Real checkout needs Stripe keys, Price IDs and a webhook endpoint (section 7).
- **SMTP delivery:** not tested against a real mail server; the dev outbox is used locally.
- **Supabase Storage backend:** implemented against the Storage REST API but not run against a real project. The local filesystem backend is what was tested.
- **Legal review (mandatory before commercial use):** all 12 compliance rules and the three contract templates are `pending_legal_review` and must be validated by a qualified Belgian lawyer. Examples of what needs confirming:
  - Car-Pass validity period
  - consumer warranty terms
  - mandatory contract and advert content
  - the CO₂ advert rule, which is deliberately inactive
- **Production hardening still to do:**
  - The rate limiter is in-memory per process; use Redis for multiple instances.
  - No antivirus scanning of uploads (add ClamAV or a cloud scanner).
  - No automated E2E suite in CI yet: the browser walkthrough was run manually with Playwright.
  - Monitoring and alerting are implemented (Sentry + e-mail alerts) but only tested against a local fake Sentry server; verify with a real DSN.
  - Backups and a DPA/privacy policy are needed.
- **Dealer-platform integrations** (2dehands, AutoScout24, …) are intentionally absent. Adverts are checked from pasted text or an uploaded file, and nothing is published automatically.
- **Deviations from the requested stack:**
  - Authentication is implemented in FastAPI (bcrypt + JWT) instead of Supabase Auth. Docker was unavailable for a local Supabase, and this keeps RLS tenant context under the API's control. Moving to Supabase Auth would mean mapping `auth.uid()` into the existing RLS policies.
  - A single relational Postgres schema is used, which is Supabase-compatible.
