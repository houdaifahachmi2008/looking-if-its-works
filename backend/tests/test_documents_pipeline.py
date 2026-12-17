"""Uploads, validation, OCR, extraction and the end-to-end analysis pipeline (rule-based engine, no AI key)."""
from conftest import make_account
from synthetic_docs import (PLATE, VIN, blank_png, car_pass, injection_doc, inspection, pdf_with_javascript, registration,
                            scanned_registration_png)


def _vehicle(acc, **kw):
    return acc.post("/api/vehicles", json={"brand": "Volkswagen", "model": "Golf", "mileage_km": 91000, **kw}).json()


def _upload(acc, vid, name, data, mime="application/pdf"):
    return acc.post(f"/api/vehicles/{vid}/documents", files={"file": (name, data, mime)})


def test_upload_validation_rejects_bad_files(client, owner):
    v = _vehicle(owner)
    assert _upload(owner, v["id"], "x.pdf", b"MZ\x90\x00 not a pdf").json()["detail"] == "unsupported_file_type"
    assert _upload(owner, v["id"], "x.pdf", b"").json()["detail"] == "empty_file"
    assert _upload(owner, v["id"], "x.pdf", pdf_with_javascript()).json()["detail"] == "pdf_active_content"
    assert _upload(owner, v["id"], "x.pdf", b"%PDF-1.4 garbage").json()["detail"] == "pdf_corrupt"


def test_full_pipeline_consistent_vehicle(client, owner):
    v = _vehicle(owner, vin=VIN, registration_number=PLATE, fuel_type="diesel", first_registration_date="2019-03-12")
    for name, data in [("carpass.pdf", car_pass()), ("inschrijving.pdf", registration()), ("keuring.pdf", inspection())]:
        r = _upload(owner, v["id"], name, data)
        assert r.status_code == 201, r.text
    docs = owner.get(f"/api/vehicles/{v['id']}/documents").json()
    assert {d["doc_type"] for d in docs} == {"car_pass", "registration", "inspection"}
    assert all(d["processing_status"] == "done" and d["text_extraction_method"] == "pdf_text" for d in docs)
    fields = owner.get(f"/api/vehicles/{v['id']}/fields").json()
    by = {}
    for f in fields:
        by.setdefault(f["field_name"], []).append(f)
    assert {f["normalized_value"] for f in by["vin"]} == {VIN}
    assert len(by["mileage_record"]) == 3
    assert all(f["verification_status"] == "unverified" and f["grounded"] for f in fields)
    assert all(f["document_name"] and f["page_number"] == 1 for f in fields)
    findings = owner.get(f"/api/vehicles/{v['id']}/findings").json()
    codes = {(f["code"], f["severity"]) for f in findings}
    assert ("mileage_consistent", "verified") in codes
    assert not any(f["severity"] == "critical" for f in findings), [f["title"] for f in findings if f["severity"] == "critical"]
    consistent = next(f for f in findings if f["code"] == "mileage_consistent")
    assert "does not prove" in consistent["description"]
    # compliance rules evaluated (professional plan): Car-Pass present is "verified"
    assert any(f["category"] == "compliance" and f["params"]["rule_code"] == "BE-CARPASS-PRESENT" and f["severity"] == "verified"
               for f in findings)
    # notification created
    assert any(n["kind"] == "analysis_complete" for n in owner.get("/api/notifications").json())


def test_conflicting_documents_produce_critical_findings(client, owner):
    v = _vehicle(owner, mileage_km=60000)
    other_vin = "WVWZZZAUZKW999999"
    _upload(owner, v["id"], "carpass.pdf", car_pass())
    _upload(owner, v["id"], "inschrijving.pdf", registration(vin=other_vin))
    findings = owner.get(f"/api/vehicles/{v['id']}/findings").json()
    vin_conflict = next(f for f in findings if f["code"] == "field_conflict" and f["params"] == {} and "VIN" in f["title"])
    assert vin_conflict["severity"] == "critical"
    assert {c["value"] for c in vin_conflict["conflicting_values"]} == {VIN, other_vin}
    assert len(vin_conflict["source_document_ids"]) == 2
    below = next(f for f in findings if f["code"] == "vehicle_mileage_below_documented")
    assert below["severity"] == "critical" and "85.400" in below["description"]
    assert all("fraud" not in f["title"].lower() for f in findings)


def test_mileage_rollback_detected(client, owner):
    v = _vehicle(owner, mileage_km=None)
    _upload(owner, v["id"], "carpass.pdf", car_pass(records=(("12/03/2019", "40.000"), ("15/04/2021", "95.000"), ("20/05/2023", "62.000"))))
    f = next(f for f in owner.get(f"/api/vehicles/{v['id']}/findings").json() if f["code"] == "mileage_decrease")
    assert f["severity"] == "critical"
    assert "not by itself proof of fraud" in f["description"]


def test_ocr_on_scanned_image(client, owner):
    v = _vehicle(owner)
    r = _upload(owner, v["id"], "scan.png", scanned_registration_png(), "image/png")
    assert r.status_code == 201
    doc = owner.get(f"/api/documents/{r.json()['id']}").json()
    assert doc["text_extraction_method"] == "ocr" and doc["doc_type"] == "registration"
    vins = [f for f in owner.get(f"/api/vehicles/{v['id']}/fields").json() if f["field_name"] == "vin"]
    assert vins and vins[0]["normalized_value"] == VIN


def test_unreadable_document_asks_for_better_upload(client, owner):
    v = _vehicle(owner)
    r = _upload(owner, v["id"], "blank.png", blank_png(), "image/png")
    assert owner.get(f"/api/documents/{r.json()['id']}").json()["processing_status"] == "unreadable"
    f = next(f for f in owner.get(f"/api/vehicles/{v['id']}/findings").json() if f["code"] == "document_unreadable")
    assert "sharper scan" in f["recommended_action"]


def test_duplicate_and_injection_detection(client, owner):
    v = _vehicle(owner)
    data = car_pass()
    _upload(owner, v["id"], "a.pdf", data)
    r = _upload(owner, v["id"], "b.pdf", data)
    assert r.json()["duplicate_of"]
    _upload(owner, v["id"], "factuur.pdf", injection_doc())
    codes = {f["code"] for f in owner.get(f"/api/vehicles/{v['id']}/findings").json()}
    assert {"duplicate_document", "document_contains_instructions"} <= codes
    # the injected text did not change anything: nothing is marked verified/compliant because of it
    assert all(f["verification_status"] == "unverified" for f in owner.get(f"/api/vehicles/{v['id']}/fields").json())


def test_review_and_apply_never_silently_overwrites(client, owner):
    v = _vehicle(owner, vin=None)
    _upload(owner, v["id"], "inschrijving.pdf", registration())
    fields = owner.get(f"/api/vehicles/{v['id']}/fields").json()
    vin_f = next(f for f in fields if f["field_name"] == "vin")
    assert owner.get(f"/api/vehicles/{v['id']}").json()["vin"] is None  # extraction never writes into the record
    assert owner.post(f"/api/fields/{vin_f['id']}/apply", json={}).json()["detail"] == "review_value_first"
    assert owner.patch(f"/api/fields/{vin_f['id']}", json={"action": "confirm"}).json()["verification_status"] == "confirmed"
    assert owner.post(f"/api/fields/{vin_f['id']}/apply", json={}).json()["vin"] == VIN
    # a different, confirmed value now exists: applying a conflicting value requires force
    owner.patch(f"/api/vehicles/{v['id']}", json={"vin": "WVWZZZAUZKW000001"})
    assert owner.post(f"/api/fields/{vin_f['id']}/apply", json={}).json()["detail"] == "vehicle_value_confirmed_use_force"
    assert owner.post(f"/api/fields/{vin_f['id']}/apply", json={"force": True}).json()["vin"] == VIN
    # corrections are audited in the vehicle history
    actions = [e["action"] for e in owner.get(f"/api/vehicles/{v['id']}/timeline").json()]
    assert "field.confirm" in actions and "vehicle.field_applied" in actions and "document.uploaded" in actions


def test_document_versioning(client, owner):
    v = _vehicle(owner)
    d1 = _upload(owner, v["id"], "cp.pdf", car_pass(issued="01/01/2026")).json()
    d2 = owner.post(f"/api/vehicles/{v['id']}/documents", files={"file": ("cp2.pdf", car_pass(), "application/pdf")},
                    data={"replaces": d1["id"]}).json()
    assert d2["version"] == 2
    chain = owner.get(f"/api/documents/{d2['id']}/versions").json()
    assert [c["version"] for c in chain] == [2, 1]
    assert len(owner.get(f"/api/vehicles/{v['id']}/documents").json()) == 1
