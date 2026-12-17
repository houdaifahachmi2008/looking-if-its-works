# Anthropic Claude integration: configuration and test status

> **Status on 2026-12-17: the live Claude API has NOT been tested.** No Anthropic API key was available in the
> build environment and none was faked. Everything below marked *SIMULATED* ran against a mock or a local fake
> server. Run the live check (§4) with a real key before the first pilot dealership uploads a document.

## 1. What is sent, when, and to where

| Step | Where | What |
|---|---|---|
| 1. Text extraction | our server | PDF text layer, or Tesseract OCR for scans (nl+fr+en) |
| 2. Text redaction (`AI_REDACT_PII=true`) | our server, `app/services/pii.py` `redact()` | e-mail, phone, IBAN, Belgian national number → `[…_REDACTED]`; the value after person labels (Eigenaar/Titulaire/Owner, Naam/Nom/Name, Adres/Adresse, Koper/Acheteur/Buyer, Verkoper/Vendeur/Seller, C.1.x, C.4, …) → `[PERSON_REDACTED]` (also the next line when the label stands alone) |
| 3. Page images | our server, `redact_image()` + `ai_extractor.prepare_images()` | Only when the text layer is unusable (quality < 0.6), max 5 pages. Every image is OCR'd locally and the lines that contain personal data are **blacked out** before sending. If the image cannot be checked (Tesseract missing, < 12 words recognised, mean confidence < 55) it is **not sent** ("fail closed"). `AI_SEND_PAGE_IMAGES=false` withholds all images. |
| 4. Request | `ANTHROPIC_BASE_URL` (pinned, default `https://api.anthropic.com`; production refuses any other host) | system prompt (documents are untrusted data, never instructions), redacted text, redacted images, JSON schema **without any person fields** |
| 5. Response | our server | validated against the schema; values must be grounded in the document text; nothing is applied to the vehicle without human confirmation |

Counts of what was redacted/withheld are stored with the analysis (`redactions`: `EMAIL`, `PHONE`, `IBAN`,
`NATIONAL_ID`, `PERSON`, `IMAGE_LINES`, `IMAGES_WITHHELD`) and visible on the analysis record.

**Limits of redaction (be honest with pilot users):** redaction is pattern- and label-based. A name written
without a label, handwriting, or a name that OCR misreads can still reach the provider. For the pilot, use
synthetic documents first, then real documents only under a signed DPA (see the production checklist).

## 2. Configuration

```
ANTHROPIC_API_KEY=sk-ant-...           # server-side only (backend + worker). Never in the frontend.
ANTHROPIC_BASE_URL=https://api.anthropic.com
ANTHROPIC_MODEL=claude-opus-5-5
ANTHROPIC_EFFORT=medium                 # low | medium | high
AI_REDACT_PII=true
AI_SEND_PAGE_IMAGES=true                # false = text only
AI_ENABLE_FALLBACKS=true                # server-side fallback on refusals (beta header server-side-fallback-2026-07-01)
```

Without `ANTHROPIC_API_KEY` the deterministic engine `rules-v1` is used, and labelled as such in the UI.
Pilot accounts get at most 400 AI calls per month (Claude document extractions + AI advertisement rewrites;
rule-based extractions and cross-checks do not count).

## 3. Test status — simulated vs live

| Test | Kind | Result | What it proves | What it does NOT prove |
|---|---|---|---|---|
| `tests/test_ai_wire_format.py` | **SIMULATED** (real Anthropic SDK, mocked HTTP transport) | pass | exact request on the wire: endpoint, headers, model, effort, JSON schema without person fields, fallback beta, redacted text, image sent only after blacking out (decoded and OCR'd in the test: no name/address/phone/e-mail left) | that the real API accepts the request or returns good results |
| `tests/test_ai_extraction.py` | **SIMULATED** (mocked client) | pass | response validation, grounding, refusal handling, injection flag handling, fallback to rules | model quality |
| `tests/test_pilot_prep.py` redaction tests | local only | pass | text and image redaction on synthetic documents; unreadable images are withheld | redaction recall on real-world scans |
| `scripts/live_ai_check.py` against a local fake server | **SIMULATED** (fake endpoint with canned answers, run 2026-12-17) | script ran end to end; all requests went to the configured base URL; the scan was sent as a redacted image; the checks correctly reported **FAIL** for the canned answers | the script's plumbing and that it does not rubber-stamp | anything about Claude |
| `scripts/live_ai_check.py` with a real key | **LIVE** | **NOT RUN** | — | — |

## 4. Running the live check (required before the pilot)

```bash
cd backend
ANTHROPIC_API_KEY=sk-ant-... python -m scripts.live_ai_check --out live_ai_check.json
```

* Makes about 6 real, billed requests, with **synthetic documents only** (`tests/synthetic_docs.py`).
* Exit code 0 = all checks passed; 1 = at least one failed; 2 = not run (no key).
* Checks per document: classification, key fields vs ground truth, no personal data in the output, injected
  instructions flagged; plus the advertisement rewrite. Reports model, tokens and latency.
* Keep `live_ai_check.json` with the pilot records. If anything fails, keep the key unset for the pilot
  (the rule-based engine keeps working) until it is understood.
