"""End-to-end run of the synthetic dossiers through the REAL application (HTTP API + background worker).

    # terminal 1: uvicorn app.main:app --port 8000     (dev config, SMTP empty -> dev_outbox.log)
    # terminal 2: python -m app.worker
    cd backend && python -m scripts.run_synthetic_e2e --out tests/synthetic_datasets/results/raw

For every dossier it does what a garage employee does in the web app, through the same API endpoints the
web app calls:
  1. log in as the (fictional) dealership          (register + e-mail verification link from the dev outbox)
  2. create the vehicle with the data read from the car itself
  3. upload the Car-Pass, registration certificate, inspection certificate and sales contract
  4. wait for document extraction (worker; rules-v1 unless ANTHROPIC_API_KEY is configured)
  5. run the cross-checks              (POST /vehicles/{id}/analyze; also runs the compliance checklist)
  6. read the compliance results       (part of the findings list)
  7. run the advertisement checker     (upload the advert file -> text -> check)
  8. download the PDF report
and stores everything the application returned in <out>/Dxx.json (+ the PDF report).

Safety: refuses to run against anything but localhost - synthetic documents must never reach production.
"""
import argparse
import json
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

import httpx

DATASET = Path(__file__).resolve().parents[1] / "tests" / "synthetic_datasets"
OUTBOX = Path(__file__).resolve().parents[1] / "dev_outbox.log"
PASSWORD = "Synthetic-Dealer-2026"
MIME = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}


class Dealer:
    def __init__(self, api: httpx.Client, info: dict, run_id: str):
        self.api = api
        slug = info["legal_name"].split()[1].lower()
        self.email = f"e2e-{slug}-{run_id}@{slug}-garage-synthetic.be"
        r = api.post("/api/auth/register", json={"email": self.email, "password": PASSWORD, "full_name": "Test Medewerker",
                                                 "organisation_name": info["legal_name"].rsplit(" ", 1)[0], "language": "en"})
        r.raise_for_status()
        token = self._verification_token()
        api.post("/api/auth/verify-email", json={"token": token}).raise_for_status()
        tok = api.post("/api/auth/login", json={"email": self.email, "password": PASSWORD}).json()["access_token"]
        api.cookies.clear()
        self.h = {"Authorization": f"Bearer {tok}"}
        me = api.get("/api/auth/me", headers=self.h).json()
        self.h["X-Organisation-Id"] = me["organisations"][0]["id"]
        # onboarding: the dealer fills in the company details (needed for the identification rule)
        self.patch("/api/organisation", json={"legal_name": info["legal_name"], "enterprise_number": info["enterprise_number"],
                                              "address_line": info["address"], "postal_code": info["postal_code"],
                                              "city": info["city"], "country": "BE"}).raise_for_status()

    def _verification_token(self) -> str:
        for _ in range(50):
            for line in reversed(OUTBOX.read_text().splitlines()):
                m = json.loads(line)
                if m["to"] == self.email and "verify-email?token=" in m["body"]:
                    return m["body"].split("token=")[1].split()[0]
            time.sleep(0.1)
        raise RuntimeError("verification e-mail not found in dev_outbox.log (is SMTP_HOST empty?)")

    def get(self, url, **kw):
        return self.api.get(url, headers=self.h, **kw)

    def post(self, url, **kw):
        return self.api.post(url, headers=self.h, **kw)

    def patch(self, url, **kw):
        return self.api.patch(url, headers=self.h, **kw)


def wait(pred, what, timeout=180):
    t0 = time.time()
    while time.time() - t0 < timeout:
        res = pred()
        if res:
            return res
        time.sleep(0.5)
    raise TimeoutError(f"timed out waiting for {what}")


def run_dossier(dealer: Dealer, folder: Path, exp: dict, out: Path) -> dict:
    cv = exp["correct_vehicle"]
    t0 = time.time()
    log = {"dossier_id": exp["dossier_id"], "steps": []}

    def step(name, **info):
        log["steps"].append({"step": name, "t": round(time.time() - t0, 2), **info})

    # 2. create the vehicle (values the employee reads from the car / intake sheet)
    fr = cv["first_registration_date"]
    v = dealer.post("/api/vehicles", json={
        "brand": cv["brand"], "model": cv["model"], "version": cv["version"], "vin": cv["vin"],
        "registration_number": cv["registration_number"], "first_registration_date": fr, "manufacturing_year": int(fr[:4]),
        "mileage_km": cv["mileage_km_at_sale"], "fuel_type": cv["fuel_type"], "transmission": cv["transmission"],
        "engine_power_kw": cv["engine_power_kw"], "sale_price": cv["sale_price_eur"]})
    v.raise_for_status()
    vid = v.json()["id"]
    step("vehicle_created", vehicle_id=vid)

    # 3. upload documents
    uploads = []
    for name in exp["upload_order"]:
        data = (folder / name).read_bytes()
        r = dealer.post(f"/api/vehicles/{vid}/documents",
                        files={"file": (name, data, MIME[name.rsplit('.', 1)[1]])})
        uploads.append({"file": name, "status": r.status_code, "response": r.json()})
    step("uploaded", files=[u["file"] for u in uploads], statuses=[u["status"] for u in uploads])

    # 4. wait for extraction
    def docs_done():
        docs = dealer.get(f"/api/vehicles/{vid}/documents").json()
        return docs if all(d["processing_status"] in ("done", "unreadable", "failed") for d in docs) else None
    docs = wait(docs_done, "document processing")

    def no_pending():
        a = dealer.get("/api/analyses", params={"vehicle_id": vid, "limit": 200}).json()
        return a if a and all(x["status"] in ("done", "failed") for x in a) else None
    wait(no_pending, "automatic analyses")
    step("extraction_done", statuses={d["original_filename"]: d["processing_status"] for d in docs})

    # 5+6. explicit cross-check + compliance run (the "Run analysis" button)
    aid = dealer.post(f"/api/vehicles/{vid}/analyze").json()["analysis_id"]
    analyses = wait(lambda: (lambda a: a if any(x["id"] == aid and x["status"] in ("done", "failed") for x in a) else None)(
        dealer.get("/api/analyses", params={"vehicle_id": vid, "limit": 200}).json()), "cross-check")
    step("crosscheck_done", status=next(x["status"] for x in analyses if x["id"] == aid))

    # 7. advertisement checker: upload the advert -> text -> check against the vehicle
    ad_file = folder / exp["advertisement_file"]
    r = dealer.post("/api/advertisements/extract-text",
                    files={"file": (ad_file.name, ad_file.read_bytes(), MIME[ad_file.suffix[1:]])})
    ad_text = r.json().get("text") if r.status_code == 200 else None
    ad = None
    if ad_text:
        ad = dealer.post("/api/advertisements", json={"vehicle_id": vid, "text": ad_text, "language": exp["language"],
                                                      "improve": True}).json()
    step("ad_checked", extract_status=r.status_code, findings=len(ad["findings"]) if ad else None)

    # results as the employee sees them
    fields = dealer.get(f"/api/vehicles/{vid}/fields", params={"lang": "en"}).json()
    findings = dealer.get(f"/api/vehicles/{vid}/findings", params={"lang": "en"}).json()
    docs = dealer.get(f"/api/vehicles/{vid}/documents").json()

    # 8. PDF report
    rep = dealer.get(f"/api/vehicles/{vid}/report.pdf", params={"lang": "en"})
    pdf_path = out / f"{exp['dossier_id']}_report.pdf"
    report = {"status": rep.status_code, "content_type": rep.headers.get("content-type"), "bytes": len(rep.content)}
    if rep.status_code == 200:
        pdf_path.write_bytes(rep.content)
        from pypdf import PdfReader
        import io
        rd = PdfReader(io.BytesIO(rep.content))
        report["pages"] = len(rd.pages)
        report["text"] = "\n".join(p.extract_text() or "" for p in rd.pages)
        report["file"] = pdf_path.name
    step("report", **{k: v for k, v in report.items() if k != "text"})
    log.update({"vehicle_id": vid, "uploads": uploads, "documents": docs, "fields": fields, "findings": findings,
                "advertisement": {"extracted_text": ad_text, "result": ad}, "analyses": analyses, "report": report,
                "duration_s": round(time.time() - t0, 1)})
    return log


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--out", default=str(DATASET / "results" / "raw"))
    ap.add_argument("--only", nargs="*", help="dossier ids, e.g. D01 D07")
    ap.add_argument("--dataset", default=str(DATASET), help="dataset folder (default: the D-set; holdout: .../holdout)")
    args = ap.parse_args()
    host = urlparse(args.api).hostname
    if host not in ("localhost", "127.0.0.1"):
        print("REFUSED: synthetic test documents may only be sent to a local development instance.", file=sys.stderr)
        return 2
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    api = httpx.Client(base_url=args.api, timeout=120)
    health = api.get("/api/admin/health")  # 401 expected; just proves the API is up
    if health.status_code not in (401, 403):
        print("API not reachable", file=sys.stderr)
        return 2
    run_id = uuid.uuid4().hex[:6]
    ds = Path(args.dataset)
    index = json.loads((ds / "expected_results" / "index.json").read_text())
    dealers: dict[str, Dealer] = {}
    summary = []
    for item in index:
        if args.only and item["id"] not in args.only:
            continue
        exp = json.loads((ds / "expected_results" / f"{item['id']}.json").read_text())
        key = exp["dealer"]["legal_name"]
        if key not in dealers:
            dealers[key] = Dealer(api, exp["dealer"], run_id)
        res = run_dossier(dealers[key], ds / item["folder"], exp, out)
        res["engine"] = sorted({a["engine"] for a in res["analyses"] if a["kind"] == "document_extraction" and a["engine"]})
        (out / f"{item['id']}.json").write_text(json.dumps(res, indent=2, ensure_ascii=False))
        print(f"{item['id']}  {res['duration_s']:5.1f}s  engine={','.join(res['engine'])}  "
              f"findings={len(res['findings'])}  ad={'ok' if res['advertisement']['result'] else 'NO TEXT'}  "
              f"report={res['report']['status']}")
        summary.append(item["id"])
    print(f"ran {len(summary)} dossiers (run id {run_id})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
