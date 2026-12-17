"""Data minimisation before anything is sent to an AI provider.

Vehicle checks need vehicle data (VIN, plate, dates, mileage, technical data), not the identity of the people
on the documents. Two layers remove personal data:

1. Pattern redaction: e-mail addresses, IBANs, Belgian national register numbers, phone numbers.
2. Label redaction: the value after labels that introduce a person or an address (owner/holder on a
   registration certificate, buyer/seller on invoices and contracts, name, address ...), in NL/FR/EN and the
   EU registration-certificate field codes C.1.x.

`redact()` applies both to text. `redact_image()` applies both to a page image: it locates the text with
Tesseract (TSV output with word boxes) and paints solid black boxes over every line that contains personal
data. When the image cannot be analysed (no OCR, unreadable image) it returns None, and the caller must NOT
send the image (fail closed).
"""
import io
import re
import shutil
import subprocess
import tempfile

PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,4})?\b")),
    # Belgian national register number: YY.MM.DD-XXX.CC
    ("NATIONAL_ID", re.compile(r"\b\d{2}[.\s]?\d{2}[.\s]?\d{2}[-\s]?\d{3}[.\s]?\d{2}\b")),
    ("PHONE", re.compile(r"(?<![\w])(?:\+32|0032|0)\s?[1-9](?:[\s./-]?\d){7,8}(?!\d)")),
]

# Labels that introduce a natural person or an address. Matched at the start of a line (after optional
# whitespace / a field code), followed by a colon. "E-mailadres:" etc. do not match (start of line required).
_PERSON_LABELS = (
    r"eigenaar|houder|titularis|naam|voornaam|familienaam|adres|woonplaats|domicilie|koper|verkoper|klant|"
    r"bestuurder|propri[ée]taire|titulaire|nom|pr[ée]nom|adresse|domicile|acheteur|vendeur|client|conducteur|"
    r"owner|holder|name|first\s+name|surname|address|buyer|seller|customer|driver|"
    r"c\.1(?:\.\d)?|c\.4(?:\.\w)?"  # EU registration certificate: C.1.1 name, C.1.2 first name, C.1.3 address
)
LABEL_LINE_RX = re.compile(rf"(?im)^(?P<label>[ \t]*(?:\(?[A-Z]\.\d[\d.]*\)?\s*)?(?:{_PERSON_LABELS})\b[^:\n]{{0,25}}:)"
                           r"[ \t]*(?P<value>[^\n]*)$")
LABEL_ONLY_RX = re.compile(rf"(?i)^\s*(?:\(?[A-Z]\.\d[\d.]*\)?\s*)?(?:{_PERSON_LABELS})\b[^:]{{0,25}}:\s*$")


def redact(text: str) -> tuple[str, dict[str, int]]:
    counts: dict[str, int] = {}
    for label, rx in PATTERNS:
        text, n = rx.subn(f"[{label}_REDACTED]", text)
        if n:
            counts[label] = n

    n_person = 0

    def _person(m: re.Match) -> str:
        nonlocal n_person
        if not m.group("value").strip():
            return m.group(0)
        n_person += 1
        return f"{m.group('label')} [PERSON_REDACTED]"
    text = LABEL_LINE_RX.sub(_person, text)
    # A label alone on its line: the value is on the next line
    lines = text.split("\n")
    for i, line in enumerate(lines[:-1]):
        if LABEL_ONLY_RX.match(line) and lines[i + 1].strip() and "REDACTED" not in lines[i + 1]:
            lines[i + 1] = "[PERSON_REDACTED]"
            n_person += 1
    text = "\n".join(lines)
    if n_person:
        counts["PERSON"] = n_person
    return text, counts


def _line_is_personal(line_text: str) -> bool:
    if any(rx.search(line_text) for _, rx in PATTERNS):
        return True
    return bool(LABEL_LINE_RX.match(line_text)) or bool(LABEL_ONLY_RX.match(line_text))


def redact_image(image: bytes, tesseract_cmd: str = "tesseract", languages: str = "nld+fra+eng",
                 pad: int = 6, min_words: int = 12, min_confidence: float = 55.0) -> tuple[bytes, int] | None:
    """Black out every text line on the image that contains personal data.

    Returns (PNG bytes, number of redacted lines), or None if the image could not be analysed - in that case
    the image must not be sent to an external service. Redaction can only cover text that OCR recognises, so
    an image on which OCR recognises fewer than `min_words` words with mean confidence >= `min_confidence`
    is treated as not analysable (a name OCR cannot read cannot be blacked out either)."""
    from PIL import Image, ImageDraw
    if not shutil.which(tesseract_cmd):
        return None
    try:
        img = Image.open(io.BytesIO(image))
        img.load()
        img = img.convert("RGB")
    except Exception:
        return None
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        img.save(f, format="PNG")
        f.flush()
        try:
            r = subprocess.run([tesseract_cmd, f.name, "stdout", "-l", languages, "--psm", "3", "tsv"],
                               capture_output=True, timeout=120)
        except (subprocess.TimeoutExpired, OSError):
            return None
    if r.returncode != 0:
        return None
    # Group words into lines: key = (block, paragraph, line)
    lines: dict[tuple, list[tuple[str, int, int, int, int]]] = {}
    order: list[tuple] = []
    confidences: list[float] = []
    for row in r.stdout.decode("utf-8", "ignore").splitlines()[1:]:
        cols = row.split("\t")
        if len(cols) < 12 or cols[0] != "5" or not cols[11].strip():
            continue
        key = (cols[2], cols[3], cols[4])
        if key not in lines:
            lines[key] = []
            order.append(key)
        lines[key].append((cols[11], int(cols[6]), int(cols[7]), int(cols[8]), int(cols[9])))
        try:
            confidences.append(float(cols[10]))
        except ValueError:
            pass
    if len(confidences) < min_words or sum(confidences) / len(confidences) < min_confidence:
        return None
    draw = ImageDraw.Draw(img)
    redacted = 0
    blackout_next = False
    for key in order:
        words = lines[key]
        text = " ".join(w[0] for w in words)
        personal = _line_is_personal(text)
        if personal or blackout_next:
            x0 = min(w[1] for w in words) - pad
            y0 = min(w[2] for w in words) - pad
            x1 = max(w[1] + w[3] for w in words) + pad
            y1 = max(w[2] + w[4] for w in words) + pad
            if personal and LABEL_LINE_RX.match(text) and not LABEL_ONLY_RX.match(text):
                x1 = img.width  # the value may continue beyond the recognised words
            draw.rectangle([max(0, x0), max(0, y0), min(img.width, x1), min(img.height, y1)], fill="black")
            redacted += 1
        blackout_next = bool(LABEL_ONLY_RX.match(text))
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue(), redacted
