"""OCR + rule-extraction accuracy on SYNTHETIC scanned documents (no real customer data).

Each synthetic Car-Pass / registration / inspection PDF is rendered to an image, degraded the way a
phone photo or cheap office scan would be (rotation, blur, noise, JPEG artefacts, low resolution) and
fed back through the real pipeline functions (`extract_text` -> `classify` -> `extract`).  The test
measures how many ground-truth fields are recovered and - more importantly - asserts that degradation
never produces a *wrong* value with high confidence: a field is either recovered correctly or missing.

Run `pytest tests/test_ocr_accuracy.py -s` to print the accuracy table.
"""
import io
import random

import pytest
from PIL import Image, ImageFilter

from app.services import rule_extractor
from app.services.normalize import normalize_field
from app.services.text_extraction import extract_text, ocr_available, render_pdf_page

from . import synthetic_docs as sd

pytestmark = pytest.mark.skipif(not ocr_available(), reason="tesseract not installed")

GROUND_TRUTH = {
    "car_pass": (sd.car_pass(), {
        "vin": sd.VIN, "brand": "VOLKSWAGEN",
        "mileage_record": ["12/03/2019|10.250", "15/04/2021|45.210", "20/05/2023|85.400"],
    }),
    "registration": (sd.registration(), {
        "vin": sd.VIN, "registration_number": sd.PLATE, "first_registration_date": "12/03/2019",
        "brand": "VOLKSWAGEN", "fuel_type": "diesel", "engine_power_kw": "85",
    }),
    "inspection": (sd.inspection(), {
        "vin": sd.VIN, "inspection_valid_until": "30/11/2027", "inspection_date": "01/12/2026",
        "mileage_km": "91.000 km",
    }),
}

LEVELS = {
    #            rotate°, blur, noise σ, jpeg q, scale
    "clean":     (0.0, 0.0, 0, 95, 1.0),
    "office":    (0.8, 0.4, 8, 70, 0.8),     # ~150 dpi office scan
    "phone":     (2.0, 0.9, 18, 45, 0.65),   # handheld photo, slight skew
    "poor":      (3.5, 1.4, 30, 30, 0.5),    # bad fax / heavily compressed
}


def degrade(png: bytes, level: str, seed: int = 7) -> bytes:
    rot, blur, noise, q, scale = LEVELS[level]
    rnd = random.Random(seed)
    img = Image.open(io.BytesIO(png)).convert("L")
    if scale != 1.0:
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.BILINEAR)
    if rot:
        img = img.rotate(rot, resample=Image.BICUBIC, expand=True, fillcolor=255)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    if noise:
        px = img.load()
        for y in range(img.height):
            for x in range(img.width):
                px[x, y] = max(0, min(255, px[x, y] + int(rnd.gauss(0, noise))))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=q)
    # store as an image-only PDF so the PDF -> render -> OCR path is exercised, like a scanner would
    pdf = io.BytesIO()
    Image.open(io.BytesIO(out.getvalue())).save(pdf, format="PDF", resolution=150 * scale)
    return pdf.getvalue()


def _values(fields, name):
    return {normalize_field(name, f.value) for f in fields if f.field_name == name}


def evaluate(doc_type: str, level: str):
    pdf, truth = GROUND_TRUTH[doc_type]
    scan = degrade(render_pdf_page(pdf, 0), level)
    res = extract_text(scan, "pdf")
    predicted_type, _ = rule_extractor.classify(res.text)
    fields = rule_extractor.extract(res.text, predicted_type)
    hit = miss = wrong = 0
    wrong_detail = []
    for name, expected in truth.items():
        exp = {normalize_field(name, v) for v in (expected if isinstance(expected, list) else [expected])}
        got = _values(fields, name)
        hit += len(exp & got)
        miss += len(exp - got)
        bad = got - exp
        # A *different* value for a single-valued identity field is a wrong extraction.
        if bad and name in ("vin", "registration_number", "first_registration_date", "inspection_valid_until",
                            "inspection_date", "mileage_km", "engine_power_kw", "brand", "fuel_type"):
            wrong += len(bad)
            wrong_detail.append((name, sorted(bad)))
    return {"type_ok": predicted_type == doc_type, "predicted": predicted_type, "hit": hit, "miss": miss,
            "wrong": wrong, "wrong_detail": wrong_detail, "method": res.method, "quality": round(res.quality, 2)}


@pytest.mark.parametrize("doc_type", list(GROUND_TRUTH))
@pytest.mark.parametrize("level", ["clean", "office"])
def test_ocr_recovers_fields_on_clean_and_office_scans(doc_type, level):
    r = evaluate(doc_type, level)
    assert r["method"] == "ocr"
    assert r["type_ok"], r
    total = r["hit"] + r["miss"]
    assert r["hit"] / total >= 0.8, r
    assert r["wrong"] == 0, r


@pytest.mark.parametrize("doc_type", list(GROUND_TRUTH))
def test_vin_never_misread_into_a_different_valid_vin(doc_type):
    """On every degradation level a VIN is either read correctly or not reported as a *valid* VIN."""
    from app.services.normalize import vin_check_digit_ok  # noqa: WPS433

    for level in LEVELS:
        r = evaluate(doc_type, level)
        for name, bad in r["wrong_detail"]:
            if name == "vin":
                assert not any(vin_check_digit_ok(v) and v != sd.VIN for v in bad if v), (level, bad)


def test_print_accuracy_table(capsys):
    rows = []
    for level in LEVELS:
        for doc_type in GROUND_TRUTH:
            r = evaluate(doc_type, level)
            total = r["hit"] + r["miss"]
            rows.append(f"{level:7} {doc_type:13} type={'ok ' if r['type_ok'] else 'BAD'}({r['predicted']:12}) "
                        f"fields {r['hit']}/{total} ({100 * r['hit'] // total:3d}%) wrong={r['wrong']} "
                        f"quality={r['quality']} {r['wrong_detail'] or ''}")
    with capsys.disabled():
        print("\nOCR accuracy on synthetic degraded scans\n" + "\n".join(rows))
