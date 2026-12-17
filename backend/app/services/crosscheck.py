"""AI cross-check engine (deterministic part).

AI extraction produces candidate values; THIS module decides consistency using plain, testable rules.
It never labels anything as fraud and never states that a mileage is genuine."""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from .normalize import format_be_plate, models_compatible, vin_check_digit_ok, vin_issues
from .rule_extractor import detect_injection

SOURCE_VEHICLE = "vehicle_record"

IDENTITY_FIELDS_BASIC = ["vin", "registration_number", "brand"]
IDENTITY_FIELDS_ADVANCED = ["model", "first_registration_date", "manufacturing_year", "fuel_type", "transmission",
                            "engine_power_kw"]
CONFLICT_SEVERITY = {"vin": "critical", "first_registration_date": "critical", "registration_number": "warning",
                     "brand": "critical", "model": "warning", "fuel_type": "warning", "transmission": "warning",
                     "engine_power_kw": "warning", "manufacturing_year": "warning"}


VIN_EXPECTED_DOC_TYPES = {"car_pass", "registration", "inspection", "sales_contract"}


@dataclass
class DocInfo:
    id: str
    name: str
    doc_type: str | None
    status: str
    sha256: str
    text: str = ""
    error: str | None = None
    method: str | None = None  # pdf_text | ocr | vision | none
    ai_flagged_injection: bool = False


@dataclass
class FieldInfo:
    document_id: str
    field_name: str
    value: str
    normalized: str | None
    confidence: float = 1.0
    grounded: bool = True
    verification_status: str = "unverified"
    page: int | None = None


@dataclass
class Finding:
    code: str
    severity: str
    params: dict = field(default_factory=dict)
    source_document_ids: list[str] = field(default_factory=list)
    conflicting_values: list[dict] = field(default_factory=list)
    # exact locations the finding is based on: [{"document_id", "page", "field"}] (AUD-10)
    source_refs: list[dict] = field(default_factory=list)


def _source_name(doc_id: str, docs: dict[str, DocInfo]) -> str:
    return "vehicle_record" if doc_id == SOURCE_VEHICLE else docs[doc_id].name if doc_id in docs else doc_id


def _loc(e: "FieldInfo", docs: dict[str, DocInfo]) -> str:
    """Human-readable source incl. page, e.g. 'carpass.pdf p.1'."""
    name = _source_name(e.document_id, docs)
    return f"{name} p.{e.page}" if e.page and e.document_id != SOURCE_VEHICLE else name


def _refs(entries) -> list[dict]:
    out, seen = [], set()
    for e in entries:
        if e.document_id == SOURCE_VEHICLE:
            continue
        key = (e.document_id, e.page, e.field_name)
        if key not in seen:
            seen.add(key)
            out.append({"document_id": e.document_id, "page": e.page, "field": e.field_name})
    return out


def run_crosscheck(vehicle: dict, docs: list[DocInfo], fields: list[FieldInfo], advanced: bool = True,
                   today: date | None = None) -> list[Finding]:
    today = today or date.today()
    findings: list[Finding] = []
    doc_map = {d.id: d for d in docs}
    real_docs = [d for d in docs]

    if not real_docs:
        findings.append(Finding("no_documents", "info"))

    # --- document health
    seen_hash: dict[str, DocInfo] = {}
    for d in real_docs:
        if d.status == "unreadable":
            findings.append(Finding("document_unreadable", "warning", {"doc": d.name, "reason": d.error or "-"}, [d.id]))
        elif d.status == "failed":
            findings.append(Finding("document_processing_failed", "warning", {"doc": d.name}, [d.id]))
        if d.sha256 in seen_hash:
            findings.append(Finding("duplicate_document", "info", {"doc": d.name, "other": seen_hash[d.sha256].name},
                                    [d.id, seen_hash[d.sha256].id]))
        else:
            seen_hash[d.sha256] = d
        if (d.text and detect_injection(d.text)) or d.ai_flagged_injection:
            findings.append(Finding("document_contains_instructions", "warning", {"doc": d.name}, [d.id]))

    usable = [f for f in fields if f.normalized and f.verification_status != "rejected"]

    # --- identity fields: compare documents and the vehicle record
    check_fields = IDENTITY_FIELDS_BASIC + (IDENTITY_FIELDS_ADVANCED if advanced else [])
    by_field: dict[str, list[FieldInfo]] = defaultdict(list)
    for f in usable:
        by_field[f.field_name].append(f)
    for fname in check_fields:
        entries = list(by_field.get(fname, []))
        vval = vehicle.get(fname)
        if vval not in (None, ""):
            from .normalize import normalize_field
            nv = normalize_field(fname, vval)
            if nv:
                entries.append(FieldInfo(SOURCE_VEHICLE, fname, str(vval), nv, 1.0, True, "confirmed"))
        if not entries:
            continue
        groups: dict[str, list[FieldInfo]] = defaultdict(list)
        for e in entries:
            groups[e.normalized].append(e)
        if fname == "model" and len(groups) > 1:
            keys = list(groups)
            # merge compatible model names ("Golf" vs "Golf 1.6 TDI")
            merged: dict[str, list[FieldInfo]] = {}
            for k in keys:
                target = next((m for m in merged if models_compatible(m, k)), None)
                merged.setdefault(target or k, []).extend(groups[k])
            groups = merged
        if fname == "engine_power_kw" and len(groups) > 1:
            nums = sorted(int(k) for k in groups)
            if nums[-1] - nums[0] <= 2:  # rounding tolerance
                groups = {str(nums[0]): [e for g in groups.values() for e in g]}
        if fname == "vin" and len(groups) > 1 and _vin_ocr_misread(groups, doc_map):
            # Only OCR-confusable characters differ and the odd value comes from an OCR'd scan: most likely a reading
            # error, not a different vehicle. Still reported - the dealer compares the document by eye (SYN-15).
            findings.append(Finding(
                "vin_possible_misread", "warning",
                {"values": ", ".join(f"{_display(fname, k)} ({'; '.join(sorted({_loc(e, doc_map) for e in g}))})"
                                     for k, g in groups.items())},
                sorted({e.document_id for e in entries if e.document_id != SOURCE_VEHICLE}), source_refs=_refs(entries)))
            continue
        if len(groups) > 1:
            values_desc = ", ".join(
                f"{_display(fname, k)} ({'; '.join(sorted({_loc(e, doc_map) for e in g}))})"
                for k, g in groups.items())
            findings.append(Finding(
                "field_conflict", CONFLICT_SEVERITY.get(fname, "warning"), {"field": fname, "values": values_desc},
                sorted({e.document_id for e in entries if e.document_id != SOURCE_VEHICLE}),
                [{"value": _display(fname, k), "sources": sorted({_loc(e, doc_map) for e in g}),
                  "document_ids": sorted({e.document_id for e in g})} for k, g in groups.items()], _refs(entries)))
        elif len({e.document_id for e in entries}) >= 2:
            only = next(iter(groups))
            findings.append(Finding("field_consistent", "verified",
                                    {"field": fname, "count": len({e.document_id for e in entries}), "value": _display(fname, only)},
                                    sorted({e.document_id for e in entries if e.document_id != SOURCE_VEHICLE}),
                                    source_refs=_refs(entries)))

    # --- key documents that should identify the vehicle but show no VIN (SYN-06). Without it the document cannot be
    # tied to this vehicle, so the cross-check for that document is incomplete rather than "consistent".
    vin_docs = {f.document_id for f in fields if f.field_name == "vin" and f.verification_status != "rejected"}
    for d in real_docs:
        if d.status == "done" and d.doc_type in VIN_EXPECTED_DOC_TYPES and d.id not in vin_docs:
            findings.append(Finding("document_vin_missing", "warning", {"doc": d.name}, [d.id]))

    # --- VIN validity
    all_vins = {e.normalized: e for e in by_field.get("vin", [])}
    if vehicle.get("vin"):
        from .normalize import normalize_vin
        all_vins.setdefault(normalize_vin(vehicle["vin"]), FieldInfo(SOURCE_VEHICLE, "vin", vehicle["vin"], normalize_vin(vehicle["vin"])))
    if not all_vins:
        findings.append(Finding("vin_missing", "warning"))
    for vin, e in all_vins.items():
        issues = vin_issues(vin)
        if issues:
            findings.append(Finding("vin_invalid", "critical", {"vin": vin, "reason": ", ".join(issues)},
                                    [] if e.document_id == SOURCE_VEHICLE else [e.document_id], source_refs=_refs([e])))
        elif vin_check_digit_ok(vin) is False and advanced:
            findings.append(Finding("vin_check_digit", "info", {"vin": vin},
                                    [] if e.document_id == SOURCE_VEHICLE else [e.document_id], source_refs=_refs([e])))

    # --- mileage chronology
    findings.extend(_mileage_checks(vehicle, usable, doc_map))

    # --- inspection validity
    for e in by_field.get("inspection_valid_until", []):
        try:
            d = date.fromisoformat(e.normalized)
        except ValueError:
            continue
        if d < today:
            # critical (SYN-10): with an expired certificate the buyer cannot register the vehicle, so the sale is
            # blocked until a new inspection. The legal compliance rule keeps its own severity pending legal review.
            findings.append(Finding("inspection_expired", "critical", {"date": d.isoformat()}, [e.document_id],
                                    source_refs=_refs([e])))

    # --- data quality
    unverified = [f for f in fields if f.verification_status == "unverified"]
    if unverified:
        findings.append(Finding("fields_awaiting_verification", "info", {"count": len(unverified)}))
    weak = [f for f in fields if f.verification_status == "unverified" and (f.confidence < 0.6 or not f.grounded)]
    if weak:
        names = sorted({f.field_name for f in weak})
        findings.append(Finding("low_confidence_fields", "info", {"count": len(weak), "fields": ", ".join(names)},
                                sorted({f.document_id for f in weak}), source_refs=_refs(weak)))
    for f in findings:
        if not f.source_refs and f.source_document_ids:
            f.source_refs = [{"document_id": d, "page": None, "field": None} for d in f.source_document_ids]
    return findings


_OCR_CONFUSABLE = [set("0ODQ"), set("1IL7T"), set("5S"), set("2Z"), set("8B"), set("6G"), set("4A")]


def _ocr_confusable(a: str, b: str) -> bool:
    if len(a) != len(b):
        return False
    diff = [(x, y) for x, y in zip(a, b) if x != y]
    return 0 < len(diff) <= 3 and all(any(x in g and y in g for g in _OCR_CONFUSABLE) for x, y in diff)


def _vin_ocr_misread(groups: dict, doc_map: dict) -> bool:
    """True if one group holds the value of every non-OCR source and every other group comes only from OCR'd
    documents and differs from it only in OCR-confusable characters."""
    def ocr_only(g):
        return all(e.document_id in doc_map and doc_map[e.document_id].method == "ocr" for e in g)
    trusted = [k for k, g in groups.items() if not ocr_only(g)]
    if len(trusted) != 1:
        return False
    ref = trusted[0]
    return all(_ocr_confusable(ref, k) for k in groups if k != ref)


def _display(fname: str, norm: str) -> str:
    if fname == "registration_number":
        return format_be_plate(norm) or norm
    return norm


def _mileage_checks(vehicle: dict, fields: list[FieldInfo], doc_map: dict) -> list[Finding]:
    out: list[Finding] = []
    records: list[tuple[date, int, str]] = []
    pages: dict[tuple[date, int, str], int | None] = {}
    for f in fields:
        if f.field_name == "mileage_record" and f.normalized and "|" in f.normalized:
            d, km = f.normalized.split("|")
            rec = (date.fromisoformat(d), int(km), f.document_id)
            records.append(rec)
            pages.setdefault(rec, f.page)
    # a stand-alone odometer reading on a dated document is also a record; an inspection report is dated
    # by its inspection date (AUD-11), other documents by their document date
    doc_dates: dict[str, str] = {}
    for f in fields:
        if f.field_name == "inspection_date" and f.normalized:
            doc_dates[f.document_id] = f.normalized
    for f in fields:
        if f.field_name == "document_date" and f.normalized:
            doc_dates.setdefault(f.document_id, f.normalized)
    for f in fields:
        if f.field_name == "mileage_km" and f.normalized and f.document_id in doc_dates:
            try:
                rec = (date.fromisoformat(doc_dates[f.document_id]), int(f.normalized), f.document_id)
            except ValueError:
                continue
            records.append(rec)
            pages.setdefault(rec, f.page)
    records = sorted(set(records))

    def ref(rec) -> dict:
        return {"document_id": rec[2], "page": pages.get(rec), "field": "mileage"}

    def loc(rec) -> str:
        name = _source_name(rec[2], doc_map)
        return f"{name} p.{pages[rec]}" if pages.get(rec) else name
    if not records:
        out.append(Finding("no_mileage_evidence", "warning"))
        return out
    problems = False
    by_date: dict[date, set[int]] = defaultdict(set)
    by_date_docs: dict[date, set[str]] = defaultdict(set)
    for d, km, doc in records:
        by_date[d].add(km)
        by_date_docs[d].add(doc)
    for d, kms in by_date.items():
        if len(kms) > 1:
            problems = True
            out.append(Finding("mileage_same_date_conflict", "warning",
                               {"date": d.isoformat(), "values": ", ".join(f"{k:,} km".replace(",", ".") for k in sorted(kms))},
                               sorted(by_date_docs[d] - {SOURCE_VEHICLE}),
                               [{"value": f"{k} km", "date": d.isoformat()} for k in sorted(kms)],
                               [ref(r) for r in records if r[0] == d]))
    max_so_far: tuple[date, int, str] | None = None
    for rec in records:
        d, km, doc = rec
        if max_so_far and d > max_so_far[0] and km < max_so_far[1]:
            problems = True
            out.append(Finding(
                "mileage_decrease", "critical",
                {"earlier_date": max_so_far[0].isoformat(), "earlier_km": _km(max_so_far[1]),
                 "later_date": d.isoformat(), "later_km": _km(km)},
                sorted({max_so_far[2], doc} - {SOURCE_VEHICLE}),
                [{"value": f"{max_so_far[1]} km", "date": max_so_far[0].isoformat(), "sources": [loc(max_so_far)]},
                 {"value": f"{km} km", "date": d.isoformat(), "sources": [loc(rec)]}],
                [ref(max_so_far), ref(rec)]))
        if not max_so_far or km > max_so_far[1]:
            max_so_far = rec
    vkm = vehicle.get("mileage_km")
    if vkm is not None and max_so_far and int(vkm) < max_so_far[1]:
        problems = True
        out.append(Finding("vehicle_mileage_below_documented", "critical",
                           {"vehicle_km": _km(int(vkm)), "documented_km": _km(max_so_far[1]), "date": max_so_far[0].isoformat()},
                           [max_so_far[2]],
                           [{"value": f"{vkm} km", "sources": ["vehicle_record"]},
                            {"value": f"{max_so_far[1]} km", "date": max_so_far[0].isoformat(),
                             "sources": [loc(max_so_far)]}], [ref(max_so_far)]))
    if not problems and len(records) >= 2:
        out.append(Finding("mileage_consistent", "verified", {"count": len(records)}, sorted({r[2] for r in records}),
                           source_refs=[ref(r) for r in records]))
    return out


def _km(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def max_documented_mileage(fields: list[FieldInfo]) -> tuple[int, str] | None:
    best = None
    for f in fields:
        if f.field_name == "mileage_record" and f.normalized and "|" in f.normalized:
            d, km = f.normalized.split("|")
            if not best or int(km) > best[0]:
                best = (int(km), d)
        elif f.field_name == "mileage_km" and f.normalized:
            if not best or int(f.normalized) > best[0]:
                best = (int(f.normalized), "")
    return best
