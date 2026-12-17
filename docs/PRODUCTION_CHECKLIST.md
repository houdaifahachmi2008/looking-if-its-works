# Production deployment checklist (private pilot)

Tick every box before the first pilot dealership signs up. "Owner" = who signs it off. Items marked
**BLOCKER** must not be skipped.

## A. Legal and data protection
- [ ] **BLOCKER** Contract templates and the 12 compliance rules reviewed by a qualified Belgian legal
      professional (they are `pending_legal_review`; the UI says so). Until then, tell pilot users they are drafts.
- [ ] **BLOCKER** Data-processing agreement (DPA) signed with each pilot dealership; privacy notice published.
- [ ] **BLOCKER** DPA / sub-processor terms in place with: Anthropic (if AI is on), hosting, database/storage
      (Supabase EU), e-mail provider, Sentry (EU region).
- [ ] Record of processing activities updated (AI extraction, redaction, retention 7 years after sale by default).
- [ ] Pilot agreement: duration, limits, no fee, data export/deletion at the end.

## B. Infrastructure
- [ ] PostgreSQL 14+ in the EU, app role **not** superuser/BYPASSRLS; daily backups + PITR; **restore tested**.
- [ ] Storage: `STORAGE_BACKEND=supabase`, private bucket, bucket backed up separately.
- [ ] HTTPS everywhere; reverse proxy `client_max_body_size 25m` (= `MAX_REQUEST_MB`).
- [ ] API: `uvicorn app.main:app --workers N`; at least one worker `python -m app.worker`.
- [ ] `REDIS_URL` set if more than one API process/instance.
- [ ] `TRUSTED_PROXY_HOPS` matches the real proxy chain (Vercel rewrite: 1).
- [ ] Tesseract with `nld`, `fra`, `eng` in the image (`/api/admin/health` → `ocr_available: true`).
- [ ] Disk for `EXPORT_TMP_DIR` ≥ size of the largest organisation's files.
- [ ] Cron: `python -m app.maintenance` hourly (retention + stale jobs). The worker also runs the frequent
      maintenance/alert checks every `MAINTENANCE_INTERVAL_SECONDS`.
- [ ] `alembic upgrade head` run (revision `0005_pilot_preparation`); `alembic check` shows no drift.
- [ ] Frontend built with the correct `API_URL` (baked in at build time).

## C. Configuration (see README §3 for every variable)
- [ ] `ENVIRONMENT=production` — the API/worker refuse to start on unsafe settings (weak `JWT_SECRET`,
      `COOKIE_SECURE=false`, non-https `FRONTEND_URL`, local storage, inline processing, non-Anthropic `ANTHROPIC_BASE_URL`).
- [ ] `JWT_SECRET` freshly generated (≥ 48 random bytes), stored in the host's secret manager.
- [ ] `PLATFORM_ADMIN_EMAILS` = only the people who run the pilot (rights end when removed from the list).
- [ ] SMTP configured and **a real e-mail received** (verification, invitation, password reset).
- [ ] `PILOT_MODE=true`, `PILOT_SIGNUP_CODES` with one unguessable code per dealership, `PILOT_DURATION_DAYS`.
- [ ] Stripe: leave unset for a pilot-only launch (pilot accounts are never billed), or configure as in README §7.

## D. AI provider
- [ ] **BLOCKER (if AI is on)** `python -m scripts.live_ai_check --out live_ai_check.json` run with the
      production key, exit code 0, report archived (docs/AI_INTEGRATION.md §4). Not done yet as of 2026-12-17.
- [ ] `AI_REDACT_PII=true`; decide `AI_SEND_PAGE_IMAGES` (true = scans readable by AI after black-out;
      false = text only, safer, lower recall on scans).
- [ ] `ANTHROPIC_BASE_URL` unset or `https://api.anthropic.com`; key only on API + worker, never in the frontend.
- [ ] Spending limit set in the Anthropic console (≈ 3 dealerships × 400 calls/month).

## E. Monitoring and alerting
- [ ] `SENTRY_DSN` (EU project) on API and worker; `RELEASE` = git SHA.
- [ ] **Verify with a real DSN** (only simulated so far): as platform admin, call a test error or stop the
      worker for > `ALERT_QUEUE_MINUTES` with a queued job, and confirm the event/alert arrives in Sentry and
      at `ALERT_EMAILS`. Check in Sentry that the event contains no request body, cookies, names or e-mail addresses.
- [ ] Sentry alert rule: notify on new issues and on events tagged `alert:*`.
- [ ] `ALERT_EMAILS` set to an address that is read daily.
- [ ] External uptime monitor (e.g. every 5 min): `GET /api/health` (200) and `GET /api/health/queue`
      (200; 503 = worker down/backlog). The worker cannot alert about itself being down.
- [ ] Admin panel → **Pilot** tab shows health: AI configured, OCR, error monitoring on, alert e-mails set, queue empty.

## F. Security checks on the deployed system
- [ ] `GET /api/health` returns only `{"status":"ok"}`.
- [ ] Logout then reuse of the old token → 401 `session_ended`.
- [ ] Sign-up without a pilot code → refused.
- [ ] Upload of a > 25 MB body → 413.
- [ ] Response headers: HSTS, CSP, X-Frame-Options (frontend); cookies `Secure; HttpOnly; SameSite=Lax`.
- [ ] Antivirus scanning of uploads: not implemented — accepted risk for the pilot (PDF active content is rejected) or add ClamAV.

## G. Pilot operations
- [ ] Each dealership gets: its sign-up code, docs/PILOT_ONBOARDING.md, a contact person.
- [ ] First session with each dealership uses synthetic or test documents before real ones.
- [ ] Weekly review of the **Pilot** tab (usage, failed jobs, errors per pilot) and of Sentry.
- [ ] End of pilot: admin → Organisations → **End pilot** (moves to a normal trial), or export + delete on request.
