"""Rule-based compliance evaluation. Rules come from the database (versioned, admin-editable);
each check_type maps to a deterministic evaluator. Result per rule: met | not_met | cannot_verify.
AI never decides compliance."""
from dataclasses import dataclass, field
from datetime import date

from .crosscheck import FieldInfo, Finding, max_documented_mileage


@dataclass
class ComplianceContext:
    vehicle: dict
    organisation: dict
    doc_types: dict[str, list[str]]          # doc_type -> [document ids]
    fields: list[FieldInfo]
    contract: dict | None = None
    advertisement: dict | None = None         # {"text":..., "stated": {...}, "issue_codes": [...]}
    today: date = field(default_factory=date.today)
    # documents that could not be read or whose type is unknown: a required document may be among them (SYN-07)
    unidentified_doc_ids: list[str] = field(default_factory=list)



def _field_values(ctx: ComplianceContext, name: str, doc_ids: list[str] | None = None) -> list[FieldInfo]:
    return [f for f in ctx.fields if f.field_name == name and f.normalized and f.verification_status != "rejected"
            and (doc_ids is None or f.document_id in doc_ids)]


def evaluate_rule(rule, ctx: ComplianceContext) -> tuple[str, dict, list[str]]:
    """Returns (outcome, detail(dict lang->text), source_document_ids)."""
    ct, p = rule.check_type, rule.params or {}
    if ct == "document_present":
        ids = ctx.doc_types.get(p["doc_type"], [])
        if not ids and ctx.unidentified_doc_ids:
            # An unreadable scan may be exactly this document: "missing" would be a false, alarming statement.
            return "cannot_verify", _unidentified(), ctx.unidentified_doc_ids
        if not ids:
            return "not_met", {}, []
        if p.get("valid_field"):
            vals = _field_values(ctx, p["valid_field"], ids)
            if not vals:
                return "cannot_verify", _d("Validity date could not be read.", "Geldigheidsdatum kon niet gelezen worden.",
                                           "La date de validité n'a pas pu être lue."), ids
            latest = max(date.fromisoformat(v.normalized) for v in vals)
            if latest < ctx.today:
                return "not_met", _d(f"Valid until {latest} (expired).", f"Geldig tot {latest} (vervallen).",
                                     f"Valable jusqu'au {latest} (expiré)."), ids
        return "met", {}, ids
    if ct == "document_recent":
        ids = ctx.doc_types.get(p["doc_type"], [])
        if not ids and ctx.unidentified_doc_ids:
            return "cannot_verify", _unidentified(), ctx.unidentified_doc_ids
        if not ids:
            return "cannot_verify", _d("Document not present.", "Document niet aanwezig.", "Document absent."), []
        dates = [date.fromisoformat(v.normalized) for v in _field_values(ctx, "document_date", ids)]
        if not dates:
            return "cannot_verify", _d("Document date could not be read.", "Documentdatum kon niet gelezen worden.",
                                       "La date du document n'a pas pu être lue."), ids
        age = (ctx.today - max(dates)).days
        if age > int(p.get("max_age_days", 60)):
            return "not_met", _d(f"Document is {age} days old.", f"Document is {age} dagen oud.", f"Le document date de {age} jours."), ids
        return "met", _d(f"Document is {age} days old.", f"Document is {age} dagen oud.", f"Le document date de {age} jours."), ids
    if ct == "carpass_mileage_not_above_current":
        ids = ctx.doc_types.get("car_pass", [])
        if not ids:
            return "cannot_verify", _d("No Car-Pass in the file.", "Geen Car-Pass in het dossier.", "Pas de Car-Pass dans le dossier."), []
        best = max_documented_mileage([f for f in ctx.fields if f.document_id in ids and f.verification_status != "rejected"])
        vkm = ctx.vehicle.get("mileage_km")
        if not best or vkm is None:
            return "cannot_verify", _d("Mileage not available.", "Kilometerstand niet beschikbaar.", "Kilométrage non disponible."), ids
        if int(vkm) < best[0]:
            return "not_met", _d(f"Vehicle: {vkm} km, Car-Pass: {best[0]} km.", f"Voertuig: {vkm} km, Car-Pass: {best[0]} km.",
                                 f"Véhicule : {vkm} km, Car-Pass : {best[0]} km."), ids
        return "met", {}, ids
    if ct == "vehicle_fields_present":
        missing = [f for f in p["fields"] if ctx.vehicle.get(f) in (None, "")]
        if missing:
            return "not_met", _missing(missing), []
        return "met", {}, []
    if ct == "organisation_fields_present":
        missing = [f for f in p["fields"] if not ctx.organisation.get(f)]
        if missing:
            return "not_met", _missing(missing), []
        return "met", {}, []
    if ct == "contract_fields_present":
        if not ctx.contract:
            return "cannot_verify", _d("No contract prepared yet.", "Nog geen contract opgemaakt.", "Aucun contrat préparé."), []
        missing = [f for f in p["fields"] if ctx.contract.get(f) in (None, "")]
        return ("not_met", _missing(missing), []) if missing else ("met", {}, [])
    if ct == "contract_warranty_min":
        if not ctx.contract:
            return "cannot_verify", _d("No contract prepared yet.", "Nog geen contract opgemaakt.", "Aucun contrat préparé."), []
        if ctx.contract.get("buyer_type") not in ("consumer", "consument", "consommateur"):
            return "met", _d("Buyer is not a consumer.", "Koper is geen consument.", "L'acheteur n'est pas un consommateur."), []
        try:
            months = int(ctx.contract.get("warranty_months") or 0)
        except ValueError:
            months = 0
        if months < int(p.get("min_months", 12)):
            return "not_met", _d(f"Warranty stated: {months} months.", f"Vermelde garantie: {months} maanden.",
                                 f"Garantie mentionnée : {months} mois."), []
        return "met", {}, []
    if ct == "ad_consistency":
        if not ctx.advertisement:
            return "cannot_verify", {}, []
        bad = [c for c in ctx.advertisement.get("issue_codes", []) if c in ("ad_mileage_below_documented", "ad_value_mismatch")]
        return ("not_met", {}, []) if bad else ("met", {}, [])
    if ct == "ad_price_total":
        if not ctx.advertisement:
            return "cannot_verify", {}, []
        codes = ctx.advertisement.get("issue_codes", [])
        if "ad_price_vat_unclear" in codes or any(c == "ad_missing_info:price" for c in codes):
            return "not_met", {}, []
        return "met", {}, []
    if ct == "ad_mentions":
        if not ctx.advertisement:
            return "cannot_verify", {}, []
        txt = (ctx.advertisement.get("text") or "").lower()
        return ("met", {}, []) if any(pt in txt for pt in p.get("patterns", [])) else ("not_met", {}, [])
    return "cannot_verify", _d(f"Unknown check type {ct}.", f"Onbekend controletype {ct}.", f"Type de contrôle inconnu {ct}."), []


def _d(en: str, nl: str, fr: str) -> dict:
    return {"en": en, "nl": nl, "fr": fr}


def _missing(fields: list[str]) -> dict:
    from ..i18n import field_label
    return {lg: {"en": "Missing: ", "nl": "Ontbreekt: ", "fr": "Manquant : "}[lg] + ", ".join(field_label(f, lg) for f in fields)
            for lg in ("en", "nl", "fr")}


def evaluate_rules(rules, ctx: ComplianceContext, applies_to: set[str]) -> list[tuple[object, Finding]]:
    out = []
    for rule in rules:
        if not rule.is_active or rule.applies_to not in applies_to:
            continue
        outcome, detail, docs = evaluate_rule(rule, ctx)
        severity = {"met": "verified", "not_met": rule.severity, "cannot_verify": "warning"}[outcome]
        if outcome == "cannot_verify" and rule.severity == "info":
            severity = "info"
        params = {"rule_code": rule.code, "rule_version": rule.version, "rule_title": rule.title,
                  "rule_description": rule.description, "detail": detail, "legal_source": rule.legal_source,
                  "source_url": rule.source_url, "effective_date": str(rule.effective_date) if rule.effective_date else None,
                  "review_date": str(rule.review_date) if rule.review_date else None,
                  "legal_review_status": rule.legal_review_status, "outcome": outcome}
        out.append((rule, Finding(f"rule_{outcome}", severity, params, docs)))
    return out


def _unidentified() -> dict:
    return _d("Not found among the readable documents, but some documents could not be read or identified. Check them manually.",
              "Niet gevonden bij de leesbare documenten, maar sommige documenten konden niet gelezen of herkend worden. Controleer ze manueel.",
              "Absent des documents lisibles, mais certains documents n'ont pas pu être lus ou identifiés. Vérifiez-les manuellement.")


def unidentified_doc_ids(docs) -> list[str]:
    """Documents that are unreadable, failed, or of unknown type ('other' with low confidence)."""
    out = []
    for d in docs:
        if d.processing_status in ("unreadable", "failed") or (
                d.processing_status == "done" and d.doc_type in (None, "other") and (d.doc_type_confidence or 0) < 0.5):
            out.append(str(d.id))
    return out
