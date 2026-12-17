"""Plain-dict serialisers shared by routers."""
from .i18n import doc_type_label, field_label, render_finding
from .services.normalize import format_be_plate


def iso(v):
    return v.isoformat() if v is not None else None


def num(v):
    return float(v) if v is not None else None


def vehicle_out(v, extra: dict | None = None) -> dict:
    return {"id": str(v.id), "reference": v.reference, "brand": v.brand, "model": v.model, "version": v.version,
            "registration_number": v.registration_number, "vin": v.vin,
            "first_registration_date": iso(v.first_registration_date), "manufacturing_year": v.manufacturing_year,
            "mileage_km": v.mileage_km, "fuel_type": v.fuel_type, "transmission": v.transmission,
            "engine_power_kw": v.engine_power_kw, "purchase_price": num(v.purchase_price), "sale_price": num(v.sale_price),
            "status": v.status, "description": v.description, "confirmed_fields": v.confirmed_fields or [],
            "archived_at": iso(v.archived_at), "sold_at": iso(v.sold_at), "created_at": iso(v.created_at),
            "updated_at": iso(v.updated_at), **(extra or {})}


def document_out(d, lang: str) -> dict:
    return {"id": str(d.id), "vehicle_id": str(d.vehicle_id), "kind": d.kind, "original_filename": d.original_filename,
            "mime_type": d.mime_type, "size_bytes": d.size_bytes, "page_count": d.page_count, "doc_type": d.doc_type,
            "doc_type_label": doc_type_label(d.doc_type if d.kind == "document" else d.kind, lang),
            "doc_type_confidence": num(d.doc_type_confidence), "doc_type_source": d.doc_type_source,
            "processing_status": d.processing_status, "processing_error": d.processing_error,
            "text_extraction_method": d.text_extraction_method, "text_quality": num(d.text_quality), "version": d.version,
            "supersedes_id": str(d.supersedes_id) if d.supersedes_id else None, "sha256": d.sha256,
            "created_at": iso(d.created_at), "deleted_at": iso(d.deleted_at)}


def display_value(field_name: str, value: str | None, normalized: str | None) -> str | None:
    if field_name == "mileage_record" and normalized and "|" in normalized:
        d, km = normalized.split("|")
        return f"{d}: {int(km):,} km".replace(",", ".")
    if field_name == "registration_number" and normalized:
        return format_be_plate(normalized)
    return value


def field_out(f, doc_name: str | None, lang: str) -> dict:
    effective = f.corrected_value if f.verification_status == "corrected" and f.corrected_value else f.value
    return {"id": str(f.id), "document_id": str(f.document_id), "document_name": doc_name, "vehicle_id": str(f.vehicle_id),
            "field_name": f.field_name, "field_label": field_label(f.field_name, lang), "value": f.value,
            "normalized_value": f.normalized_value, "corrected_value": f.corrected_value,
            "display_value": display_value(f.field_name, effective, f.normalized_value if f.verification_status != "corrected" else None),
            "page_number": f.page_number, "confidence": num(f.confidence), "grounded": f.grounded, "source": f.source,
            "verification_status": f.verification_status, "verified_at": iso(f.verified_at), "created_at": iso(f.created_at)}


def finding_out(f, lang: str, doc_names: dict[str, str] | None = None) -> dict:
    r = render_finding(f.code, f.params or {}, lang)
    names = [doc_names.get(str(i), str(i)) for i in (f.source_document_ids or [])] if doc_names else []
    return {"id": str(f.id), "vehicle_id": str(f.vehicle_id), "category": f.category, "code": f.code, "severity": f.severity,
            "title": r["title"], "description": r["description"], "recommended_action": r["recommended_action"],
            "source_document_ids": f.source_document_ids or [], "source_names": names,
            "source_refs": _source_refs(f, doc_names),
            "conflicting_values": f.conflicting_values or [], "origin": f.origin, "params": _public_params(f.params or {}),
            "is_current": f.is_current, "resolved_at": iso(f.resolved_at), "resolution_note": f.resolution_note,
            "advertisement_id": str(f.advertisement_id) if f.advertisement_id else None, "created_at": iso(f.created_at)}


def _source_refs(f, doc_names: dict[str, str] | None) -> list[dict]:
    """Document + page for every source of a finding (page None = the document as a whole)."""
    refs = (f.params or {}).get("source_refs") or [{"document_id": str(d), "page": None, "field": None}
                                                   for d in (f.source_document_ids or [])]
    return [{**r, "document_name": (doc_names or {}).get(str(r["document_id"]), str(r["document_id"]))} for r in refs]


def _public_params(p: dict) -> dict:
    keep = ("rule_code", "rule_version", "legal_source", "source_url", "effective_date", "review_date",
            "legal_review_status", "outcome")
    return {k: p[k] for k in keep if k in p}
