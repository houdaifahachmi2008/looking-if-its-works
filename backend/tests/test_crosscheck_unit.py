"""Unit tests for the deterministic cross-check engine and normalisation."""
from datetime import date

from app.services.crosscheck import DocInfo, FieldInfo, run_crosscheck
from app.services.normalize import normalize_field, vin_check_digit_ok, vin_issues


def F(doc, name, value):
    return FieldInfo(doc, name, value, normalize_field(name, value))


DOCS = [DocInfo("d1", "carpass.pdf", "car_pass", "done", "h1"), DocInfo("d2", "reg.pdf", "registration", "done", "h2")]


def codes(findings):
    return {(f.code, f.severity) for f in findings}


def test_vin_normalisation_and_validation():
    assert normalize_field("vin", " wvw zzz-auzkw123456 ") == "WVWZZZAUZKW123456"
    assert vin_issues("WVWZZZAUZKW12345O") == ["invalid_chars"]
    assert vin_issues("ABC") == ["length"]
    assert vin_check_digit_ok("1M8GDM9AXKP042788") is True


def test_vin_conflict_is_critical_and_lists_values():
    f = run_crosscheck({}, DOCS, [F("d1", "vin", "WVWZZZAUZKW123456"), F("d2", "vin", "WVWZZZAUZKW654321")])
    c = next(x for x in f if x.code == "field_conflict")
    assert c.severity == "critical" and c.params["field"] == "vin"
    assert {v["value"] for v in c.conflicting_values} == {"WVWZZZAUZKW123456", "WVWZZZAUZKW654321"}


def test_vin_matching_across_documents_and_record_is_verified():
    f = run_crosscheck({"vin": "WVWZZZAUZKW123456"}, DOCS, [F("d1", "vin", "WVWZZZAUZKW123456"), F("d2", "vin", "wvwzzzauzkw123456")])
    assert ("field_consistent", "verified") in codes(f)
    assert not any(x.code == "field_conflict" for x in f)


def test_vehicle_record_conflict_detected():
    f = run_crosscheck({"vin": "WVWZZZAUZKW000000"}, DOCS, [F("d1", "vin", "WVWZZZAUZKW123456")])
    c = next(x for x in f if x.code == "field_conflict")
    assert any("vehicle_record" in v["sources"] for v in c.conflicting_values)


def test_mileage_decrease_is_critical():
    fields = [F("d1", "mileage_record", "2020-01-10|50000"), F("d1", "mileage_record", "2022-01-10|42000")]
    assert ("mileage_decrease", "critical") in codes(run_crosscheck({}, DOCS, fields))


def test_mileage_same_date_conflict_and_below_documented():
    fields = [F("d1", "mileage_record", "2022-01-10|42000"), F("d2", "mileage_record", "2022-01-10|43000")]
    c = codes(run_crosscheck({"mileage_km": 30000}, DOCS, fields))
    assert ("mileage_same_date_conflict", "warning") in c and ("vehicle_mileage_below_documented", "critical") in c


def test_consistent_mileage_never_claims_genuine():
    from app.i18n import render_finding
    fields = [F("d1", "mileage_record", "2020-01-10|20000"), F("d1", "mileage_record", "2022-01-10|42000")]
    f = next(x for x in run_crosscheck({"mileage_km": 50000}, DOCS, fields) if x.code == "mileage_consistent")
    for lang, phrase in [("en", "does not prove"), ("nl", "bewijst niet"), ("fr", "ne prouve pas")]:
        assert phrase in render_finding(f.code, f.params, lang)["description"]


def test_no_mileage_evidence_and_missing_vin():
    c = codes(run_crosscheck({}, DOCS, []))
    assert ("no_mileage_evidence", "warning") in c and ("vin_missing", "warning") in c


def test_model_and_power_tolerance():
    fields = [F("d1", "model", "Golf"), F("d2", "model", "GOLF 1.6 TDI"), F("d1", "engine_power_kw", "85"), F("d2", "engine_power_kw", "86")]
    assert not any(x.code == "field_conflict" for x in run_crosscheck({}, DOCS, fields))


def test_fuel_synonyms_across_languages():
    fields = [F("d1", "fuel_type", "Benzine"), F("d2", "fuel_type", "Essence")]
    assert not any(x.code == "field_conflict" for x in run_crosscheck({}, DOCS, fields))
    fields = [F("d1", "fuel_type", "Diesel"), F("d2", "fuel_type", "Essence")]
    assert any(x.code == "field_conflict" for x in run_crosscheck({}, DOCS, fields))


def test_expired_inspection_and_rejected_values_ignored():
    fields = [F("d1", "inspection_valid_until", "01/01/2020")]
    assert ("inspection_expired", "critical") in codes(run_crosscheck({}, DOCS, fields, today=date(2026, 1, 1)))
    rej = F("d2", "vin", "WVWZZZAUZKW654321")
    rej.verification_status = "rejected"
    f = run_crosscheck({}, DOCS, [F("d1", "vin", "WVWZZZAUZKW123456"), rej])
    assert not any(x.code == "field_conflict" for x in f)


def test_basic_plan_skips_advanced_fields():
    fields = [F("d1", "fuel_type", "Diesel"), F("d2", "fuel_type", "Essence")]
    assert not any(x.code == "field_conflict" for x in run_crosscheck({}, DOCS, fields, advanced=False))
