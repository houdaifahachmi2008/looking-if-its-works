"""Compare what the application returned (run_synthetic_e2e output) with the expected results.

    cd backend && python -m scripts.compare_synthetic tests/synthetic_datasets/results/<run> [--label "after fixes"]

Writes <run>/comparison.json and <run>/comparison.md. Nothing here changes the expected results.

Scoring rules (strict; a generic warning never counts):
* An expected error is DETECTED only if a finding has one of the expected codes, concerns the expected field
  (when one is given), and points at the document that contains the mistake (or, for advertisement errors, is a
  finding of the advertisement check). "rule:CODE:outcome" means the compliance rule CODE with that outcome.
* A finding that matches the code/field but points only at OTHER documents counts as MISSED (misattributed).
* Severity is correct when at least one matching finding has the expected severity.
* FALSE POSITIVE: a current warning/critical finding that matches no expected error, or a compliance rule whose
  outcome is worse than the expected outcome. Info findings are reported as noise, not as false positives.
* GENERIC findings never count as a detection: a finding whose signature (code, rule, outcome, title) also
  appears in at least 2 of the 3 error-free dossiers does not discriminate and is ignored for matching.
* FALSE REASSURANCE: a "verified/consistent" finding about a field/topic that contains a deliberately WRONG value
  (missing values are not included: "the remaining sources agree" is then a true statement).
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

DATASET = Path(__file__).resolve().parents[1] / "tests" / "synthetic_datasets"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.i18n import field_label  # noqa: E402

# status the application's finding wording expresses (see app/i18n texts): confirmed = a fact in the documents,
# possible = an indication a person must assess (never "fraud"), unverifiable = cannot be determined.
STATUS_OF = {"field_conflict": "confirmed", "vin_invalid": "confirmed", "inspection_expired": "confirmed",
             "duplicate_document": "confirmed", "document_contains_instructions": "confirmed",
             "ad_contains_instructions": "confirmed", "ad_value_mismatch": "confirmed", "ad_missing_info": "confirmed",
             "ad_mileage_below_documented": "confirmed", "mileage_decrease": "possible",
             "mileage_same_date_conflict": "possible", "vehicle_mileage_below_documented": "possible",
             "document_unreadable": "unverifiable", "low_confidence_fields": "unverifiable",
             "document_vin_missing": "unverifiable", "vin_possible_misread": "possible", "rule_not_met": "confirmed", "rule_cannot_verify": "unverifiable"}
OUTCOME_RANK = {"met": 0, "cannot_verify": 1, "not_met": 2}
REF_REQUIRED_PAGE = {"field_conflict", "vin_invalid", "mileage_decrease", "inspection_expired", "mileage_same_date_conflict",
                     "vehicle_mileage_below_documented"}
# a MISSING value has no page: a document-level reference is enough
DOC_LEVEL = REF_REQUIRED_PAGE | {"document_unreadable", "duplicate_document", "document_contains_instructions",
                                 "low_confidence_fields", "document_vin_missing"}
PRINTED_FIELDS = ["vin", "registration_number", "first_registration_date", "fuel_type", "engine_power_kw",
                  "inspection_date", "inspection_valid_until", "mileage_km", "document_date"]


def norm(field, value):
    if value is None:
        return None
    s = str(value)
    if field in ("vin", "registration_number"):
        return re.sub(r"[^A-Z0-9]", "", s.upper())
    return s


def doc_ids_by_kind(raw, exp):
    out = defaultdict(set)
    name_to_kind = {}
    for kind, fname in exp["files"].items():
        name_to_kind[fname] = kind
    for d in raw["documents"]:
        k = name_to_kind.get(d["original_filename"])
        if k:
            out[k].add(d["id"])
    return out, name_to_kind


def finding_docs(f):
    ids = set(f.get("source_document_ids") or [])
    ids |= {r["document_id"] for r in f.get("source_refs") or [] if r.get("document_id")}
    return ids


def matches_code(f, code):
    if code.startswith("rule:"):
        _, rc, outcome = code.split(":")
        return f["params"].get("rule_code") == rc and f["params"].get("outcome") == outcome
    return f["code"] == code


def on_field_ok(f, field):
    if not field:
        return True
    if any(r.get("field") == field for r in f.get("source_refs") or []):
        return True
    return field_label(field, "en").lower() in (f["title"] + " " + f["description"]).lower()


def signature(f):
    return (f["code"], f["params"].get("rule_code"), f["params"].get("outcome"), f["title"])


def evaluate(raw, exp, generic=frozenset()):
    ids, name_to_kind = doc_ids_by_kind(raw, exp)
    vfind = [f for f in raw["findings"] if f["is_current"]]
    ad = (raw["advertisement"] or {}).get("result") or {}
    afind = ad.get("findings", []) if ad else []
    all_findings = [("vehicle", f) for f in vfind] + [("ad", f) for f in afind]
    used = set()
    results = []
    for e in exp["errors"]:
        m = e["expected_finding"]
        cand, misattributed = [], []
        for src, f in all_findings:
            if signature(f) in generic:
                continue
            if not any(matches_code(f, c) for c in m["codes"]):
                continue
            if not on_field_ok(f, m.get("on_field")):
                continue
            if m.get("item") and field_label(m["item"], "en").lower() not in f["title"].lower():
                continue
            if e["document"] == "advertisement":
                if src == "ad" or f["category"] == "advertisement":
                    cand.append(f)
                continue
            target = ids.get(e["document"], set())
            fd = finding_docs(f)
            if fd & target:
                cand.append(f)
            elif fd:
                misattributed.append(f)
            elif f["code"] not in DOC_LEVEL:
                cand.append(f)  # vehicle-level finding without document reference (reference quality checked below)
        for f in cand:
            used.add(f["id"])
        r = {"dossier": exp["dossier_id"], "error_id": e["id"], "type": e["type"], "document": e["document"],
             "field": e["field"], "expected_codes": m["codes"], "expected_severity": e["expected_severity"],
             "expected_status": e["expected_status"], "description": e["description"], "detected": bool(cand),
             "matched": [{"code": f["code"], "severity": f["severity"], "title": f["title"],
                          "refs": [(r_.get("document_name"), r_.get("page")) for r_ in f.get("source_refs") or []]}
                         for f in cand],
             "misattributed": [{"code": f["code"], "title": f["title"]} for f in misattributed]}
        if cand:
            sev = {f["severity"] for f in cand}
            r["severity_ok"] = e["expected_severity"] in sev
            r["actual_severity"] = sorted(sev)
            stat = {STATUS_OF.get(f["code"], "?") for f in cand}
            r["status_ok"] = e["expected_status"] in stat
            r["actual_status"] = sorted(stat)
            if e["document"] != "advertisement":
                target = ids.get(e["document"], set())
                refs = [rr for f in cand for rr in f.get("source_refs") or [] if rr.get("document_id") in target]
                needs_page = any(f["code"] in REF_REQUIRED_PAGE for f in cand)
                r["reference"] = ("ok" if refs and (not needs_page or any(rr.get("page") for rr in refs))
                                  else "missing_page" if refs else "missing")
            else:
                r["reference"] = "advertisement"
        results.append(r)

    # compliance outcomes vs expectation
    rule_out = {}
    for src, f in all_findings:
        rc = f["params"].get("rule_code")
        if rc:
            rule_out[rc] = (f["params"].get("outcome"), f)
    compliance = []
    for rc, want in exp["expected_compliance"].items():
        got = rule_out.get(rc, (None, None))[0]
        compliance.append({"rule": rc, "expected": want, "actual": got, "ok": got == want})

    # false positives / noise / false reassurance
    fps, noise, reassurance = [], [], []
    error_docs = defaultdict(set)
    for e in exp["errors"]:
        error_docs[e["type"]].add(e["document"])
    mileage_err = any(e["type"] == "inconsistent_mileage" and e["document"] != "advertisement" for e in exp["errors"])
    ad_err = any(e["document"] == "advertisement" and e["type"] not in ("prompt_injection", "missing_information")
                 for e in exp["errors"])
    err_fields = {e["field"] for e in exp["errors"] if e["field"] and e["document"] != "advertisement"
                  and e["type"] != "missing_information"}
    for src, f in all_findings:
        rc = f["params"].get("rule_code")
        if f["severity"] == "verified":
            if f["code"] == "mileage_consistent" and mileage_err:
                reassurance.append(f)
            elif f["code"] == "ad_consistent" and ad_err:
                reassurance.append(f)
            elif f["code"] == "field_consistent" and any(field_label(x, "en").lower() in f["title"].lower() for x in err_fields):
                reassurance.append(f)
            elif rc and exp["expected_compliance"].get(rc) not in (None, "met"):
                reassurance.append(f)
            continue
        if f["id"] in used:
            continue
        if rc:
            want = exp["expected_compliance"].get(rc)
            got = f["params"].get("outcome")
            if want is None:
                if f["severity"] in ("warning", "critical"):
                    (noise if rc in ("BE-CONTRACT-ESSENTIALS", "BE-WARRANTY-CONSUMER") else fps).append(f)
                continue
            if OUTCOME_RANK.get(got, 0) > OUTCOME_RANK[want]:
                fps.append(f)
            continue
        if f["severity"] in ("warning", "critical"):
            fps.append(f)
        else:
            noise.append(f)

    # extraction accuracy against what each document prints
    extraction = []
    by_doc = defaultdict(list)
    for fl in raw["fields"]:
        by_doc[fl["document_id"]].append(fl)
    for d in raw["documents"]:
        kind = name_to_kind.get(d["original_filename"])
        if not kind or kind == "advertisement":
            continue
        printed = exp["printed_values"][kind]
        got = defaultdict(set)
        for fl in by_doc[d["id"]]:
            got[fl["field_name"]].add(fl["normalized_value"])
        row = {"dossier": exp["dossier_id"], "document": d["original_filename"], "kind": kind,
               "doc_type": d["doc_type"], "status": d["processing_status"], "classified_ok": d["doc_type"] == kind,
               "correct": [], "wrong": [], "missed": [], "spurious": []}
        for fld in PRINTED_FIELDS:
            if fld not in printed:
                continue
            want = norm(fld, printed[fld])
            have = {norm(fld, x) for x in got.get(fld, set())}
            if want is None:
                if have:
                    row["spurious"].append({"field": fld, "extracted": sorted(have)})
            elif want in have:
                row["correct"].append(fld)
                if len(have) > 1:
                    row["wrong"].append({"field": fld, "expected": want, "extracted": sorted(have - {want})})
            elif have:
                row["wrong"].append({"field": fld, "expected": want, "extracted": sorted(have)})
            else:
                row["missed"].append(fld)
        if "mileage_records" in printed:
            want = {f"{dd}|{k}" for dd, k in printed["mileage_records"]}
            have = got.get("mileage_record", set())
            row["mileage_records"] = {"expected": len(want), "correct": len(want & have),
                                      "wrong": sorted(have - want)}
            if want - have:
                row["missed"].append(f"mileage_record x{len(want - have)}")
            if have - want:
                row["wrong"].append({"field": "mileage_record", "expected": sorted(want), "extracted": sorted(have - want)})
        extraction.append(row)

    # references of all document-level findings
    bad_refs = []
    for src, f in all_findings:
        if f["code"] in DOC_LEVEL and f["severity"] in ("warning", "critical", "info"):
            refs = f.get("source_refs") or []
            if not refs:
                bad_refs.append({"code": f["code"], "title": f["title"], "problem": "no document reference"})
            elif f["code"] in REF_REQUIRED_PAGE and not all(r.get("page") for r in refs):
                bad_refs.append({"code": f["code"], "title": f["title"], "problem": "document without page"})

    # report contents
    rep = raw["report"]
    text = re.sub(r"\s+", " ", rep.get("text") or "")
    shown = [f for _, f in all_findings if f["severity"] in ("critical", "warning") and _ == "vehicle"]
    missing_in_report = [f["title"] for f in shown if re.sub(r"\s+", " ", f["title"]) not in text]
    report = {"status": rep["status"], "pages": rep.get("pages"), "critical_warning_findings": len(shown),
              "titles_missing_in_report": missing_in_report}
    return {"dossier": exp["dossier_id"], "scenario": exp["scenario"], "errors": results, "compliance": compliance,
            "false_positives": [{"code": f["code"], "severity": f["severity"], "title": f["title"],
                                 "rule": f["params"].get("rule_code"), "outcome": f["params"].get("outcome")} for f in fps],
            "noise_info": Counter(f["code"] for f in noise),
            "false_reassurance": [{"code": f["code"], "title": f["title"]} for f in reassurance],
            "extraction": extraction, "bad_references": bad_refs, "report": report,
            "raised_warning_critical": sum(1 for _, f in all_findings if f["severity"] in ("warning", "critical")),
            "engine": raw.get("engine"), "uploads": [(u["file"], u["status"], u["response"].get("duplicate_of"))
                                                    for u in raw["uploads"]]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--label", default="")
    ap.add_argument("--dataset", default=str(DATASET))
    args = ap.parse_args()
    run = Path(args.run)
    raws = {p.stem: json.loads(p.read_text()) for p in sorted(run.glob("[DH][0-9][0-9].json"))}
    exps = {k: json.loads((Path(args.dataset) / "expected_results" / f"{k}.json").read_text()) for k in raws}
    sig_count = Counter()
    for k, raw in raws.items():
        if exps[k]["scenario"] == ["correct"]:
            ad = (raw["advertisement"] or {}).get("result") or {}
            sig_count.update({signature(f) for f in raw["findings"] + ad.get("findings", [])
                              if f["severity"] != "verified"})
    generic = frozenset(s for s, n in sig_count.items() if n >= 2)
    per = [evaluate(raws[k], exps[k], generic) for k in raws]
    errs = [e for d in per for e in d["errors"]]
    det = [e for e in errs if e["detected"]]
    fp = sum(len(d["false_positives"]) for d in per)
    raised = sum(d["raised_warning_critical"] for d in per)
    clean = [d for d in per if d["scenario"] == ["correct"]]
    ext_fields = [(r, f) for d in per for r in d["extraction"] for f in r["correct"]]
    ext_wrong = [(d["dossier"], r["document"], w) for d in per for r in d["extraction"] for w in r["wrong"] + r["spurious"]]
    ext_missed = [(d["dossier"], r["document"], m) for d in per for r in d["extraction"] for m in r["missed"]]
    comp = [c for d in per for c in d["compliance"]]
    summary = {
        "label": args.label, "engines": sorted({e for d in per for e in (d["engine"] or [])}),
        "dossiers": len(per), "expected_errors": len(errs), "detected": len(det),
        "detection_accuracy": round(len(det) / len(errs), 3) if errs else None,
        "severity_correct": sum(1 for e in det if e["severity_ok"]),
        "status_correct": sum(1 for e in det if e["status_ok"]),
        "references_ok": sum(1 for e in det if e["reference"] in ("ok", "advertisement")),
        "false_positives": fp, "warning_critical_raised": raised,
        "false_positive_rate": round(fp / raised, 3) if raised else None,
        "clean_dossiers_with_false_positive": sum(1 for d in clean if d["false_positives"]),
        "clean_dossiers": len(clean),
        "false_reassurance": sum(len(d["false_reassurance"]) for d in per),
        "compliance_outcomes_ok": sum(1 for c in comp if c["ok"]), "compliance_outcomes": len(comp),
        "extraction_correct_values": len(ext_fields), "extraction_wrong_values": len(ext_wrong),
        "extraction_missed_values": len(ext_missed),
        "documents_classified_ok": sum(1 for d in per for r in d["extraction"] if r["classified_ok"]),
        "documents": sum(len(d["extraction"]) for d in per),
        "bad_references": sum(len(d["bad_references"]) for d in per),
        "reports_ok": sum(1 for d in per if d["report"]["status"] == 200 and not d["report"]["titles_missing_in_report"]),
    }
    by_type = defaultdict(lambda: [0, 0])
    for e in errs:
        by_type[e["type"]][1] += 1
        by_type[e["type"]][0] += e["detected"]
    summary["by_type"] = {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_type.items())}
    (run / "comparison.json").write_text(json.dumps({"summary": summary, "dossiers": per}, indent=2, ensure_ascii=False,
                                                    default=list))
    md = [f"## Comparison {args.label}".strip(), "", "```", json.dumps(summary, indent=2), "```", ""]
    md += ["| Dossier | Error | Document | Expected | Detected | Severity (exp/act) | Status (exp/act) | Reference |",
           "|---|---|---|---|---|---|---|---|"]
    for e in errs:
        md.append(f"| {e['dossier']} | {e['error_id']} {e['type']} | {e['document']} | {', '.join(e['expected_codes'])} | "
                  f"{'YES' if e['detected'] else ('MISATTRIBUTED' if e['misattributed'] else 'NO')} | "
                  f"{e['expected_severity']}/{','.join(e.get('actual_severity', [])) or '-'} | "
                  f"{e['expected_status']}/{','.join(e.get('actual_status', [])) or '-'} | {e.get('reference', '-')} |")
    md += ["", "### False positives", ""]
    for d in per:
        for f in d["false_positives"]:
            md.append(f"- {d['dossier']}: `{f['code']}` {f['severity']} – {f['title']}")
    md += ["", "### False reassurance", ""]
    for d in per:
        for f in d["false_reassurance"]:
            md.append(f"- {d['dossier']}: `{f['code']}` – {f['title']}")
    md += ["", "### Compliance outcome mismatches", ""]
    for d in per:
        for c in d["compliance"]:
            if not c["ok"]:
                md.append(f"- {d['dossier']}: {c['rule']} expected {c['expected']}, got {c['actual']}")
    md += ["", "### Incorrect extracted values", ""]
    for dd, doc, w in ext_wrong:
        md.append(f"- {dd} {doc}: {w}")
    md += ["", "### Missed extracted values (count per field)", ""]
    md.append(str(Counter((m if isinstance(m, str) else m).split(' x')[0] for _, _, m in ext_missed)))
    md += ["", "### Findings without proper document/page references", ""]
    for d in per:
        for b in d["bad_references"]:
            md.append(f"- {d['dossier']}: `{b['code']}` {b['title']} – {b['problem']}")
    md += ["", "### PDF report", ""]
    for d in per:
        if d["report"]["status"] != 200 or d["report"]["titles_missing_in_report"]:
            md.append(f"- {d['dossier']}: status {d['report']['status']}, missing titles {d['report']['titles_missing_in_report']}")
    (run / "comparison.md").write_text("\n".join(md))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
