# AutoCheck AI – Pre-launch MVP audit

> **Update – pilot preparation (17 December 2026):** the statuses in §2 were updated after the pilot-preparation
> work. All Medium/Low items are now fixed or mitigated except AUD-37 (OCR on degraded scans). Remaining
> launch blockers: **AUD-40** (live Claude test, not run: no key), a **real-DSN check of monitoring (AUD-32,
> only simulated)**, and the legal review of templates/rules. Backend tests after the pilot work:
> **118 passed, 0 failed**. See `docs/PRODUCTION_CHECKLIST.md` and `docs/AI_INTEGRATION.md`.

Date: 17 December 2026 · Scope: the whole repository (`backend/`, `frontend/`) on branch `claude/amazing-goldberg-0rdpnh`.
Rules followed: no new features, synthetic data only, nothing deployed, nothing reported as working unless it was run.

## 1. Summary

| | Count |
|---|---|
| Critical | 0 found |
| High | 10, all fixed and covered by tests |
| Medium | 19: 11 fixed, 8 open (recommendations below) |
| Low | 12: 2 fixed, 10 open |
| Not testable here | live Claude API call (no API key in this environment): **AUD-40** |

**No Critical issue was found.** A systematic sweep sent garage B's credentials to every API route that takes an object id, and no garage could read or change another garage's data (§4). Row-level security is enforced by a database role without `BYPASSRLS`.

Most of the High issues were in permissions and billing:
- a platform-admin grant before e-mail verification
- write access after a subscription was cancelled
- a vehicle-limit bypass
- a double-billing path in Stripe Checkout

The others were in robustness: the worker died on a database error, rate limiting stopped working behind the proxy, and the production configuration was not validated.

**Launch blockers that remain (as of the audit; see the update note above):**
- **AUD-40:** run the live Claude test with a real key.
- **AUD-32:** connect external error monitoring (implemented since; verify with a real DSN).
- The contract templates still need review by a qualified Belgian legal professional. This was in the original specification and is unchanged.

**Test totals after the fixes:** backend **89 passed, 0 failed, 0 skipped** (`pytest tests`, 142 s); `tsc --noEmit` clean; `next build` succeeds (20 pages). The manual and load tests are listed in §5.

## 2. Findings

Legend: **Status:** Fixed = implemented in this audit and tested · Open = recommendation, not implemented.
"Confirmed before fix" means a test was run against the old code and failed, then passed after the fix.

### High

| ID | Area | Location | Problem | Fix | Status / test |
|---|---|---|---|---|---|
| AUD-01 | Auth / admin | `backend/app/routers/auth.py` `register`, `login`, `verify_email`, `_sync_admin`; `backend/app/deps.py` `require_platform_admin` | Registering with an address listed in `PLATFORM_ADMIN_EMAILS` granted platform-admin rights **before the inbox was verified**, so anyone who knew (or guessed) that address could register it and open the admin panel. | Admin is granted only after e-mail verification (checked at verification and at every login); `require_platform_admin` also requires `email_verified_at`. Removing an address from the list does **not** revoke an existing grant, so revoke it in the database (see AUD-42). | Fixed. Confirmed before fix. `test_audit.py::test_platform_admin_requires_verified_email` |
| AUD-02 | Rate limiting | `backend/app/ratelimit.py`, `backend/app/config.py` (`trusted_proxy_hops`, `redis_url`) | (a) Behind the Next.js/Vercel proxy every request has the proxy's IP, so all users shared one bucket (a self-inflicted DoS) or a forged `X-Forwarded-For` evaded the limit. (b) The limiter was in-memory and per process, so N instances allowed N× the attempts. | `client_ip()` trusts exactly `TRUSTED_PROXY_HOPS` appended hops. Optional Redis fixed-window limiter shared across instances (falls back to memory if Redis fails). **AUD-02b:** per-account login lockout (10 failures / 15 min), independent of the IP. | Fixed. Confirmed before fix. `test_rate_limiter_uses_client_ip_behind_trusted_proxy`, `test_login_lockout_per_account`. Manual: two uvicorn instances on one Redis → requests 1–20: 401, 21–22: 429 (shared). **Deployment note:** self-hosted `next start` forwards a client-supplied XFF *unchanged* (verified with an echo server), so it must sit behind Vercel or an nginx/LB that appends the IP. |
| AUD-03 | Plan limits | `backend/app/routers/vehicles.py` `update_vehicle` | Status change `sold` → for sale re-activated a vehicle without checking the plan's active-vehicle limit, so a Starter garage could exceed 15 vehicles. | `enforce_vehicle_limit` is applied on un-selling an un-archived vehicle. | Fixed. Confirmed before fix. `test_vehicle_limit_cannot_be_bypassed_by_status_change` |
| AUD-04 | Subscriptions | `backend/app/deps.py` `require_writable`; vehicles/documents routers | With a cancelled or expired subscription only *creation* was blocked; editing, archiving, confirming fields and resolving findings still worked. | New `require_writable` dependency (server-side) on every mutating vehicle/field/finding/document-type route. Reads, downloads, document deletion and GDPR export stay available. | Fixed. Confirmed before fix. `test_vehicle_edits_blocked_when_subscription_inactive`, `test_cancellation_lifecycle` |
| AUD-05 | Malicious files | `backend/app/services/files.py` `_has_active_content` | PDF active content was detected by a raw byte search, so an escaped name (`/J#61vaScript`) or an object stream bypassed it and a PDF with JavaScript was accepted. | Walks the parsed pypdf object graph (names are decoded) and rejects `/JS`, `/JavaScript`, `/Launch`, `/EmbeddedFile(s)`, `/RichMedia`, `/XFA`, `/AA` and the dangerous action types. Caps the walk at 50,000 objects (decompression-bomb guard). | Fixed. Hex-escaped variant confirmed before fix. `test_pdf_active_content_variants_rejected` (3 variants) |
| AUD-07 | Billing | `backend/app/services/billing.py` `create_checkout`; `backend/app/routers/billing.py` | A garage that already had an active, trialing or past-due Stripe subscription could start a second Checkout and be **billed twice**. | `create_checkout` raises `UseBillingPortal` → HTTP 409 `use_billing_portal`; plan changes go through the Stripe Billing Portal. | Fixed. Confirmed before fix. `test_checkout_refused_when_stripe_subscription_active` |
| AUD-10 | AI / traceability | `backend/app/services/crosscheck.py` (`_loc`, `_refs`, `Finding.source_refs`); `pipeline.py`; `serializers.py`; `services/pdf.py`; `frontend/components/domain.tsx` | Findings referred to source *documents* but not *pages*, which did not meet the requirement that every finding links to its source document and page. | Every data-derived finding stores `source_refs` (document id, name, page). Shown in the UI ("doc (page N)") and in the PDF report. Findings about a whole document fall back to page = none. | Fixed. Confirmed before fix. `test_findings_link_source_document_and_page` |
| AUD-12 | Configuration | `backend/app/config.py` `validate_production`; `main.py`; `worker.py` | A production process started happily with the default JWT secret (forgeable sessions), insecure cookies, an http URL, local disk storage or inline processing. | With `ENVIRONMENT=production` the API and the worker refuse to start on any of these. | Fixed. Confirmed before fix. `test_production_refuses_insecure_configuration` |
| AUD-14 | Worker | `backend/app/worker.py` | One transient database error in the claim loop killed the worker process, and processing stopped silently. Jobs were not protected individually. | The loop catches errors with exponential backoff (max 60 s), wraps each job, and stops gracefully on SIGTERM/SIGINT. | Fixed. Confirmed before fix. `test_worker_survives_database_errors` |
| AUD-20 | Billing | `backend/app/services/billing.py` `_sync_subscription` | When the price on a subscription event was not mapped to a plan, the plan fell back to `metadata.plan_code`, which is written at checkout and **not updated by Billing-Portal plan changes**. A downgrade/upgrade could silently keep or restore the wrong plan, and so the wrong limits. | Metadata is used only when the event carries no price. An unknown price keeps the current plan and writes an `error_logs` entry for the admin. | Fixed. Test fails with the old line and passes with the fix: `test_audit_business.py::test_unknown_price_keeps_current_plan_and_is_logged`. Upgrade/downgrade by price: `test_upgrade_and_downgrade_follow_the_stripe_price` |

### Medium

| ID | Area | Location | Problem | Fix / recommendation | Status / test |
|---|---|---|---|---|---|
| AUD-06 | Auth | `backend/app/deps.py` | A signed JWT without a valid `sub` caused HTTP 500 instead of 401. | Parse errors → 401 `invalid_token`. | Fixed. `test_tampered_and_expired_tokens_rejected` (tampered, expired, `alg=none`, no `sub`) |
| AUD-08 | Billing | `billing.py` `_sync_subscription`; `models.py` `Subscription.stripe_event_created`; migration `0004_audit_fixes.py` | Stripe does not guarantee event order; an older `past_due` event arriving late overwrote a newer `active` state. | Store the `created` timestamp of the last applied event and ignore older events for the same subscription. | Fixed. Confirmed before fix. `test_stripe_events_out_of_order_do_not_regress_state` |
| AUD-09 | Billing | `billing.py` `handle_event` | Duplicate deliveries processed concurrently on two instances could both pass the "already seen?" check. | The event id is inserted first, in the same transaction (primary key), and `IntegrityError` → "duplicate". | Fixed. 8 parallel deliveries of one event → 8×200, 1 `stripe_events` row, exactly 1 state change: `test_concurrent_duplicate_webhook_deliveries_apply_once` |
| AUD-11 | Cross-check | `crosscheck.py` mileage chronology | The odometer reading on an inspection report was ignored in the mileage chronology, so a rollback between Car-Pass and inspection went unnoticed. | Stand-alone `mileage_km` readings are dated by `inspection_date` (or else `document_date`) and included, with page refs. | Fixed. Confirmed before fix. `test_inspection_odometer_reading_used_in_chronology` |
| AUD-13 | Concurrency | `pipeline.py` `run_vehicle_analysis` | Two workers analysing the same vehicle at once could both insert a "current" finding set, causing duplicates. | Row lock on the vehicle (`SELECT … FOR UPDATE`). | Fixed. 4 simultaneous executions → no duplicate current findings: `test_concurrent_cross_checks_leave_one_current_finding_set` |
| AUD-15 | Worker | `pipeline.py` `claim_next` | Claimed jobs had no `started_at`, so jobs of a crashed worker were never re-queued by the stale-job sweep. | `started_at` is set at claim time. | Fixed. Confirmed before fix. `test_claimed_job_gets_started_at_for_stale_recovery` |
| AUD-17 | Auth | `auth.py` `login` (`_DUMMY_HASH`) | Unknown e-mails returned faster (bcrypt skipped), which allowed account enumeration by timing. | bcrypt always runs (dummy hash). | Fixed. Measured against the running API: existing account 317 ms vs unknown 312 ms (median of 5). |
| AUD-18 | Frontend | `frontend/components/vehicle-tabs.tsx` preview dialog; `frontend/lib/api.ts` `blobUrl` | **PDF preview showed an empty frame**: Chromium refuses to render a PDF inside a `sandbox=""` iframe (reproduced in a plain HTML page). | No sandbox for PDFs (images keep `<img>`). The blob is re-typed to the validated MIME type, and PDFs with active content are rejected at upload (AUD-05). | Fixed. Browser test (Playwright, full Chromium): preview renders the synthetic inspection PDF; no console/CSP errors. |
| AUD-19 | AI | `backend/app/services/ai_extractor.py` | `messages.parse()` validated the reply before `stop_reason` was checked, so a refusal or a truncated reply surfaced as a pydantic `ValidationError`. The pipeline still fell back to rules safely, but the cause was mislabelled and logged as a platform error. | `messages.create()` with `output_config.format` (`anthropic.transform_schema`). `stop_reason` (`refusal`, `max_tokens`) is checked first, then strict local validation with `model_validate_json`. | Fixed. Reproduced with the real SDK over a mock HTTP transport: `test_ai_wire_format.py::test_refusal_and_truncation_are_not_treated_as_results` |
| AUD-21 | Frontend security | `frontend/next.config.ts` | No Content-Security-Policy (XSS defence in depth, click-jacking). | CSP (`default-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`, …) plus HSTS in production. `script-src` still needs `'unsafe-inline'` for Next.js bootstrap scripts; move to nonces later. | Fixed. `curl -I` shows the header; browser smoke test (register → verify → upload → preview → data → findings → all pages, plus the admin script) has no CSP violations. |
| AUD-22 | Production | `backend/app/db.py`, `config.py` (`db_pool_size`, `db_max_overflow`), `README.md` §7 | No deployment run command (single process by default) and a fixed pool of 5 + 10 connections per process. Several workers × instances can exhaust Postgres `max_connections`. | Pool configurable (default 5 + 5, `pool_recycle`). README documents `--workers`, Redis, pool sizing and PgBouncer. | Fixed (config + docs). Load test in §5. |
| AUD-23 | GDPR / AI | `ai_extractor.py` (`FieldName`, page images) | Text is redacted (e-mail, phone, IBAN, national number), but (a) **page images of scans are sent unredacted**, and (b) the schema asks for `owner_name`, `owner_address`, `buyer_*`, `seller_*`, which no check or contract uses. | Remove the person fields from the schema (contracts take buyer data from the form), send images only when the text layer is unusable (already: quality < 0.6), consider masking the owner block on registration scans, and document the processing in the DPA / privacy notice. | **Fixed (pilot prep).** Person fields removed from the schema; label-based person redaction in text; page images OCR'd locally and personal lines blacked out, images that cannot be checked are withheld; `AI_SEND_PAGE_IMAGES=false` withholds all. `test_ai_wire_format.py`, `test_pilot_prep.py` (redaction tests). Residual risk: unlabelled or handwritten names. |
| AUD-24 | Sessions | `auth.py` `logout` | Logout only deletes the cookie; a copied JWT stays valid until it expires (default 12 h). "Log out everywhere" (`token_version`) does revoke. | Shorter TTL plus a refresh token, or a server-side session/jti denylist (Redis). | **Fixed (pilot prep).** Server-side sessions (`user_sessions`, `sid` claim): logout revokes the session, a copied token gets 401 `session_ended`. `test_pilot_prep.py::test_logout_*` |
| AUD-26 | Performance | `organisation.py` `/export` | The GDPR export ZIP is built in memory; a large garage (thousands of PDFs) could exhaust worker memory. | Build in the background to a temporary file or storage object, then e-mail a signed link. | **Fixed (pilot prep).** Export streamed table by table (`yield_per`) and file by file into a temporary ZIP on disk (`EXPORT_TMP_DIR`), sent from disk and deleted. Measured: 120 MB of files exported with < 16 MB Python peak memory. `test_export_builds_on_disk_with_bounded_memory` |
| AUD-27 | Billing | `billing.py` `invoice.payment_failed` | The first failed payment sets `past_due`, which immediately makes the account read-only; Stripe retries for days. | Grace period (e.g. stay writable until Stripe marks the subscription `unpaid`/`canceled`), with a banner. Business decision. | **Fixed (pilot prep).** `PAYMENT_GRACE_DAYS` (default 7): the account stays writable after a failed payment, with a banner and an e-mail to the owners; read-only after the grace date or when Stripe cancels. `test_payment_failure_and_cancellation_block_access`, `test_grace_period_*` |
| AUD-32 | Monitoring | — | Errors go only to the `error_logs` table (admin panel); there is no alerting, uptime check or external error tracker. | Add an error tracker (e.g. Sentry, EU region) to the API, worker and frontend; uptime check on `/api/health`; alert on queued jobs older than 10 min and on worker heartbeat. | **Implemented, simulated only.** Sentry (API, worker, maintenance; browser errors via `POST /api/client-errors`), privacy scrubbing, alert checks (queue stalled, failing jobs, error spike) by e-mail + Sentry with cooldown, `GET /api/health/queue` for an uptime monitor. Tested against a local fake Sentry ingest (`test_sentry_reporting_SIMULATED_local_ingest`); **not yet verified with a real Sentry project.** |
| AUD-37 | OCR | `services/text_extraction.py` | On degraded scans OCR recall drops sharply (table §3.1); "phone"/"poor" scans yield few or no fields. It never produced a wrong value. | Pre-process before Tesseract (deskew, binarise, upscale to ~300 dpi); with an API key the pipeline already sends page images to Claude when text quality < 0.6. | Open. Measured: `test_ocr_accuracy.py` |
| AUD-40 | AI | — | **Live Claude API test not performed**: no Anthropic key is available in this environment, and none was faked. Only the exact request produced by the real SDK and the response handling were tested (mock transport). | Run once with a real key and synthetic documents (see §3.2) before launch: check classification, extracted values vs ground truth, refusal fallback, token cost. | **Open: launch blocker.** Live check script added (`backend/scripts/live_ai_check.py`, docs/AI_INTEGRATION.md); not run, no key. |
| AUD-41 | AI config | `ai_extractor.py` `_client` | The SDK honours `ANTHROPIC_BASE_URL` from the environment, so a stray variable silently routes documents to another endpoint (it is set in this build container). | Pin `base_url` from an explicit setting, or make sure the variable is unset in production. | **Fixed (pilot prep).** `ANTHROPIC_BASE_URL` setting pinned on the client; production refuses a non-Anthropic host. |

### Low

| ID | Area | Location | Problem | Recommendation | Status |
|---|---|---|---|---|---|
| AUD-16 | Invitations | `organisation.py` `revoke_invite` | Revoking an unknown or foreign invitation id returned 200 (nothing was deleted, no leak), and there was no audit entry. | 404 + audit log entry. | Fixed. Cross-tenant sweep |
| AUD-25 | Auth | `auth.py` `register` | 409 on an existing e-mail reveals that the account exists. | Always answer "check your inbox" and e-mail the existing user instead. | **Fixed (pilot prep).** Same 201 answer; the existing owner gets an `account_exists` e-mail. `test_duplicate_registration_and_bad_login` |
| AUD-28 | Plans | `deps.py` `enforce_vehicle_limit` | After a downgrade, existing over-limit vehicles stay active (no new ones can be added). | Business decision: keep (current), or ask the user to archive. | **Mitigated (pilot prep).** Kept as is (business decision), but the over-limit count is returned by the API and shown as a banner. |
| AUD-29 | Invitations | `auth.py` accept-invitation | The member limit is checked when inviting, not when accepting, so a plan downgrade in between allows one extra member. | Re-check on accept. | **Fixed (pilot prep).** Re-checked on accept (402 `member_limit_reached`). `test_member_limit_enforced_when_invitation_is_accepted` |
| AUD-30 | Auth | AUD-02b lockout | The per-account lockout lets an attacker lock a known user out for 15 minutes. | Accepted trade-off; consider CAPTCHA after N failures instead of a hard lock. | **Mitigated (pilot prep).** The account owner is e-mailed when locked; a password reset lifts the lock at once. `test_lockout_sends_notice_and_password_reset_unlocks` |
| AUD-31 | Permissions | `documents.py` delete | Any employee can delete documents (soft delete plus a version history). | Restrict to owner/admin, or require a reason; it is already audited. | **Fixed (pilot prep).** Deleting documents requires owner/admin; employees can still delete photos (UI button hidden too). `test_employee_can_delete_photo_but_not_document` |
| AUD-33 | Info disclosure | `main.py` `/api/health` | It is public and shows whether AI, Stripe and OCR are configured, plus the storage and processing mode. | Return only `{"status":"ok"}` publicly; move the details to an admin endpoint. | **Fixed (pilot prep).** Public: `{"status":"ok"}` only; details at `GET /api/admin/health`. `test_public_health_is_minimal_and_queue_check` |
| AUD-34 | DoS | upload path | The upload size limit is enforced by the app after the body is received. | Set a `client_max_body_size` (e.g. 25 MB) on the reverse proxy. | **Fixed (pilot prep).** ASGI limit `MAX_REQUEST_MB` (413 from Content-Length or while streaming); still set the same limit on the proxy. `test_request_body_size_limit` |
| AUD-35 | Usage metering | `pipeline.py` | Cross-check jobs count towards the AI usage figures although they make no model call. | Count only jobs with an AI engine. | **Fixed (pilot prep).** Only Claude extractions and AI advert rewrites count; cross-checks and rules-v1 do not. `test_ai_quota_counts_only_real_ai_calls` |
| AUD-36 | Deployment | `frontend/next.config.ts` | `API_URL` is baked in at `next build` time (rewrites). | Documented in README §3. | Fixed (docs) |
| AUD-42 | Admin | `auth.py` `_sync_admin` | Removing an address from `PLATFORM_ADMIN_EMAILS` does not remove admin rights already granted. | Revoke on login when the address is no longer listed, or add an admin-management screen with an audit trail. | **Fixed (pilot prep).** Admin endpoints require the address to be listed now; removing it revokes access. `test_platform_admin_rights_end_when_removed_from_list` |
| AUD-39 | Frontend | `frontend/app` | `/favicon.ico` returns 404 (console error in the browser). | Add an icon. | **Fixed (pilot prep).** `app/icon.svg`. |

## 3. AI and document processing

### 3.1 OCR accuracy on synthetic degraded scans

Synthetic Car-Pass, registration and inspection PDFs (`tests/synthetic_docs.py`, fictitious data) were rendered to images and degraded. The result was stored as an image-only PDF, so the real path is exercised: PDF → render → Tesseract → classify → rule extraction. `pytest tests/test_ocr_accuracy.py -s`:

| Level (rotation, blur, noise, JPEG q, scale) | Car-Pass | Registration | Inspection | Wrong values |
|---|---|---|---|---|
| clean (0°, –, –, 95, 100%) | 5/5 | 6/6 | 4/4 | 0 |
| office scan (0.8°, 0.4, σ8, 70, 80%) | 5/5 | 6/6 | 4/4 | 0 |
| phone photo (2°, 0.9, σ18, 45, 65%) | 3/5 | 6/6 | 0/4 (type "other") | 0 |
| poor/fax (3.5°, 1.4, σ30, 30, 50%) | 0/5 (type "other") | 0/6 (type "other") | 0/4 (type "other") | 0 |

- **No degradation level produced a wrong value.** Fields are either read correctly or missing. Unreadable documents are classified "other" and get no data; nothing is invented. `test_vin_never_misread_into_a_different_valid_vin` checks this for the VIN at every level.
- Clean and office-quality scans are covered by an assertion (≥ 80% recall, 0 wrong). Phone and poor quality are reported, not asserted (AUD-37).
- Confidence handling: rule values carry 0.5–0.8 and AI values are capped at 0.95. Every extracted value is stored as *unverified* and must be confirmed by a user (`test_ai_values_are_never_applied_automatically`). Values below the confidence threshold produce a `low_confidence` finding.

### 3.2 Claude integration

- **Live call: not performed** (AUD-40). To run it: add `ANTHROPIC_API_KEY` as an environment variable in the cloud environment's settings, then start a new session. Note: that variable is readable by everyone who uses the environment, and by commands run in its sessions. Then upload the synthetic documents from `tests/synthetic_docs.py` and compare the fields with §3.1's ground truth.
- **Wire format: tested with the real SDK (anthropic 2.22.0) and a mock HTTP transport** (`tests/test_ai_wire_format.py`):
  - endpoint `/v1/messages`; beta header `server-side-fallback-2026-07-01` with `fallbacks: "default"`; the configured model
  - `output_config` carries both `effort` and the JSON-schema `format`; no `temperature`/`thinking`
  - the system prompt is first; the document is inside `<document>` tags
  - phone, e-mail and IBAN are absent from the request body
  - the key appears only in the auth header
  - a schema-conforming reply is parsed; refusals and truncation raise the right errors (AUD-19)
- Prompt injection: the documents' own instructions cannot change the system prompt. The rules engine and the AI flag `contains_embedded_instructions`. Values are grounded deterministically against the source text, and nothing is applied automatically (`test_injected_instructions_cannot_change_results`).
- Contradictory documents: VIN/mileage conflicts produce `field_conflict` and mileage findings that cite both documents and their pages. No finding uses the word "fraud", and the wording never claims mileage is genuine (`test_contradictory_and_unreadable_documents`).

## 4. Security checks that found no issue

All of these were run as tests:

- **Tenant isolation:** `test_cross_tenant_sweep_every_id_route` sends garage B's token to **every** route with an object id (GET, PATCH, POST, DELETE, plus multipart upload). The result is always 404, and garage A's data is unchanged afterwards. List endpoints show only the garage's own rows. An `X-Organisation-Id` header for a foreign garage is refused. Load test: 600 parallel requests from 25 garages → 0 foreign rows.
- **RLS:** the app DB role is not a superuser, has no `BYPASSRLS`, and `FORCE ROW LEVEL SECURITY` is on all 15 tenant tables (verified on a fresh migration).
- **CSRF:** cookie-authenticated mutations without the `X-AutoCheck-Client` header → 403. Bearer clients are unaffected (`test_cookie_session_requires_csrf_header`).
- **Sessions:** a removed member loses access immediately (`test_removed_member_loses_access_immediately`); tampered, expired and `alg=none` tokens are rejected.
- **Uploads:**
  - files are checked by magic bytes, so disguised types are rejected
  - oversized files are rejected
  - path traversal in file names is neutralised
  - stored names are reduced to `[A-Za-z0-9._ -]`
  - downloads are served inline (for preview) or as an attachment, always with `nosniff` and a `sandbox` CSP
    (`test_upload_rejects_disguised_and_oversized_files`); with Supabase storage they are served from a
    60-second signed URL on the storage origin
- **SQL injection:** all queries use SQLAlchemy expressions or bound parameters. A `grep` of `backend/app` for f-string SQL (`text(f…`, `execute(f…`) found nothing; search terms go through `ilike` parameters.
- **XSS:** React escapes output, there is no `dangerouslySetInnerHTML` with user data, and there is now a CSP.
- **Secrets:** no key is in the frontend bundle. `.env` is git-ignored. Stripe, Anthropic and Supabase keys are used server-side only.
- **GDPR:** the export contains all of the garage's data and documents, with safe names. Deletion removes the database rows and the stored files (`test_gdpr_export_and_deletion_remove_everything`).

## 5. Production readiness tests

| Test | Result |
|---|---|
| Migrations: fresh DB, `upgrade head` → `downgrade base` → `upgrade head` | Clean: 22 tables → 1 (`alembic_version`) → 22. RLS on 15 tables, 3 plans seeded. `alembic check`: no drift between models and migrations. |
| Load data: 25 garages × 300 vehicles = 7,500 vehicles, 22,500 documents, 67,500 fields, 30,000 findings (`scripts/perf_seed.py`) | Single request, p95: dashboard 60 ms, vehicle list/search/page 35–43 ms, documents 31 ms, vehicle detail/fields/findings < 18 ms |
| 25 garages in parallel, 600 requests | 1 process: 43 req/s, p50 545 ms, p95 943 ms. 4 processes (4 cores, load generator on the same machine): 108 req/s, p50 156 ms, p95 383 ms. 0 errors, 0 cross-tenant rows. The app is CPU-bound per process, so run several workers (AUD-22). |
| Rate limiting across instances (Redis) | Two instances share one limit (see AUD-02). |
| Worker reliability | DB errors survived (AUD-14), crashed jobs re-queued (AUD-15), concurrent jobs safe (AUD-13), SIGTERM handled. |
| Browser smoke test (Playwright, production build) | register → verify → dashboard → vehicle → 3 uploads → PDF preview → data → findings → every page, plus the admin panel: no page errors, no CSP violations (only `favicon.ico` 404, AUD-39). |

**Backups (recommendation, not testable here):**
- Daily backups plus point-in-time recovery (Supabase Pro PITR, or `pg_basebackup` with WAL archiving).
- A separate backup of the document bucket (versioned storage).
- Restore rehearsal before launch, with documented targets (e.g. RPO ≤ 5 min, RTO ≤ 4 h).

**Logging:** structured logs to stdout, the `error_logs` table, and an audit log of every mutation, including support access. External monitoring is missing (AUD-32).

## 6. Test inventory

Backend `pytest tests` → **89 passed**:
- 48 original tests
- `test_audit.py` (24 cases)
- `test_audit_business.py` (5)
- `test_ai_wire_format.py` (2)
- `test_ocr_accuracy.py` (10)

That adds up to 89 (48 + 24 + 5 + 2 + 10).

Frontend: `tsc --noEmit` and `next build` pass.

Manual and scripted checks (not in CI):
- Redis multi-instance limit
- Next.js `X-Forwarded-For` probe
- Playwright smoke and admin scripts
- PDF-in-sandbox reproduction
- login timing
- migration round trip
- load test
