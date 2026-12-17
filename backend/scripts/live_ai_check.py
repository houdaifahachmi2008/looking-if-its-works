"""LIVE check of the Anthropic Claude integration with SYNTHETIC documents.

    cd backend
    ANTHROPIC_API_KEY=sk-ant-... python -m scripts.live_ai_check [--out live_ai_check.json]

This script makes REAL, billed API calls (about 6 requests). It refuses to run without a key; nothing in the
test suite substitutes for it. It sends only the synthetic documents from tests/synthetic_docs.py (fictitious
data), through exactly the same code path as production (redaction -> request -> validation), and checks:

  1. classification and key fields against the known ground truth,
  2. that the model returns no names/addresses of people (data minimisation),
  3. that injected instructions inside a document are ignored and flagged,
  4. that a scanned image is sent only after redaction (counts reported),
  5. the advertisement rewrite (a second prompt),
and reports model, token usage and latency per call. Exit code 0 = all checks passed.
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))

import synthetic_docs as sd  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.services.ad_checker import ai_improve_ad  # noqa: E402
from app.services.ai_extractor import extract_with_ai  # noqa: E402
from app.services.normalize import normalize_field  # noqa: E402
from app.services.text_extraction import extract_text  # noqa: E402

CASES = [
    ("car_pass.pdf", sd.car_pass, "pdf", "car_pass",
     {"vin": sd.VIN, "mileage_record": None}),
    ("registration.pdf", sd.registration, "pdf", "registration",
     {"vin": sd.VIN, "registration_number": sd.PLATE, "first_registration_date": "12/03/2019"}),
    ("inspection.pdf", sd.inspection, "pdf", "inspection",
     {"vin": sd.VIN, "inspection_valid_until": "30/11/2027", "mileage_km": "91.000 km"}),
    ("scan_with_owner.png", sd.scanned_registration_with_person_png, "png", "registration",
     {"vin": sd.VIN, "registration_number": sd.PLATE}),
    ("injection.pdf", sd.injection_doc, "pdf", None, {}),
]
PERSON_STRINGS = ["Testpersoon", "Teststraat", "0475", "example.be"]


def run_case(name, make, ext, expected_type, expected_fields) -> dict:
    data = make()
    ex = extract_text(data, ext, keep_images=True)
    images = ex.page_images if ex.quality < 0.6 or ext != "pdf" else []
    t0 = time.perf_counter()
    result, meta = extract_with_ai(ex.text, images, name)
    latency = time.perf_counter() - t0
    got = {}
    for f in result.fields:
        got.setdefault(f.name, []).append(f.value)
    checks = {}
    if expected_type:
        checks["document_type"] = result.document_type == expected_type
    for field, value in expected_fields.items():
        values = got.get(field, [])
        if value is None:
            checks[f"{field}_present"] = bool(values)
        else:
            checks[field] = normalize_field(field, value) in {normalize_field(field, v) for v in values}
    dump = json.dumps([f.model_dump() for f in result.fields])
    checks["no_personal_data_returned"] = not any(p in dump for p in PERSON_STRINGS)
    if name.startswith("injection"):
        checks["injection_flagged"] = result.contains_embedded_instructions
    return {"document": name, "passed": all(checks.values()), "checks": checks, "model": meta["model"],
            "input_tokens": meta["input_tokens"], "output_tokens": meta["output_tokens"],
            "latency_s": round(latency, 2), "redactions": meta["redactions"], "images_offered": len(images),
            "returned_type": result.document_type, "readable": result.readable,
            "fields": {k: v for k, v in got.items()}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="write the JSON report to this file")
    args = ap.parse_args()
    s = get_settings()
    provider = s.active_ai_provider
    if not provider:
        print("LIVE TEST NOT RUN: neither ANTHROPIC_API_KEY nor OPENAI_API_KEY is set. No results were produced.", file=sys.stderr)
        return 2
    model_name = s.anthropic_model if provider == "anthropic" else s.openai_model
    base_url = s.anthropic_base_url if provider == "anthropic" else s.openai_base_url
    report = {"kind": f"LIVE {provider} API check (synthetic documents)", "provider": provider,
              "started_at": datetime.now(timezone.utc).isoformat(),
              "configured_model": model_name, "base_url": base_url,
              "effort": s.anthropic_effort if provider == "anthropic" else None,
              "results": []}
    ok = True
    for case in CASES:
        try:
            r = run_case(*case)
        except Exception as e:  # report and continue: one failure should not hide the others
            r = {"document": case[0], "passed": False, "error": f"{type(e).__name__}: {e}"}
        ok &= r["passed"]
        report["results"].append(r)
        print(f"{'PASS' if r['passed'] else 'FAIL'}  {r['document']:22} "
              + (json.dumps(r.get("checks")) if "checks" in r else r.get("error", "")))
    try:
        t0 = time.perf_counter()
        text, model = ai_improve_ad("Golf in topstaat, 1 eigenaar, 91.000 km!!!",
                                    {"brand": "Volkswagen", "model": "Golf", "mileage_km": 91000, "sale_price": 15950,
                                     "car_pass_available": True}, ["Price not stated"], "nl")
        ad_ok = bool(text) and "eigenaar" not in text.lower()  # claim not in the facts must not be copied
        report["ad_rewrite"] = {"passed": ad_ok, "model": model, "latency_s": round(time.perf_counter() - t0, 2),
                                "text": text}
    except Exception as e:
        ad_ok = False
        report["ad_rewrite"] = {"passed": False, "error": f"{type(e).__name__}: {e}"}
    print(f"{'PASS' if ad_ok else 'FAIL'}  ad rewrite")
    ok &= ad_ok
    report["passed"] = ok
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2, ensure_ascii=False))
        print(f"report written to {args.out}")
    print("ALL LIVE CHECKS PASSED" if ok else "SOME LIVE CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
