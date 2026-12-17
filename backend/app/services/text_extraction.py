"""Text extraction: embedded PDF text first, Tesseract OCR for scanned pages and images."""
import io
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field

from pypdf import PdfReader

from ..config import get_settings

MIN_PAGE_CHARS = 40


@dataclass
class PageText:
    page: int
    text: str
    method: str  # pdf_text | ocr | none


@dataclass
class ExtractionResult:
    pages: list[PageText] = field(default_factory=list)
    page_images: list[bytes] = field(default_factory=list)  # PNG renders (for vision fallback)
    ocr_available: bool = True

    @property
    def text(self) -> str:
        return "\n\n".join(f"[Page {p.page}]\n{p.text}" for p in self.pages if p.text)

    @property
    def method(self) -> str:
        methods = {p.method for p in self.pages if p.text}
        if not methods:
            return "none"
        return "ocr" if "ocr" in methods else "pdf_text"

    @property
    def quality(self) -> float:
        return text_quality(" ".join(p.text for p in self.pages))


def ocr_available() -> bool:
    return shutil.which(get_settings().tesseract_cmd) is not None


def ocr_png(png: bytes) -> str:
    s = get_settings()
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        f.write(png)
        f.flush()
        try:
            r = subprocess.run([s.tesseract_cmd, f.name, "stdout", "-l", s.ocr_languages, "--psm", "3"],
                               capture_output=True, timeout=120)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return ""
    return r.stdout.decode("utf-8", "ignore").strip()


def render_pdf_page(data: bytes, index: int, scale: float = 2.5) -> bytes:
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(data)
    try:
        page = pdf[index]
        img = page.render(scale=scale).to_pil()
        out = io.BytesIO()
        img.convert("L").save(out, format="PNG")
        return out.getvalue()
    finally:
        pdf.close()


def text_quality(text: str) -> float:
    """Rough readability score 0..1 from the share of plausible words."""
    words = re.findall(r"\S+", text)
    if len(words) < 5:
        return 0.0
    good = sum(1 for w in words if re.fullmatch(r"[A-Za-zÀ-ÿ0-9][A-Za-zÀ-ÿ0-9.,:;/\-'()€%]*", w))
    ratio = good / len(words)
    volume = min(1.0, len(words) / 25)
    return round(ratio * volume, 3)


def pdf_page_text(page) -> str:
    """Text of one PDF page with its visual LINES preserved.

    Forms and certificates usually draw a label and its value as separate text objects ("Geldig tot" ...
    "29/11/2027"); plain extraction then puts them on different lines and the label-based extraction loses the
    value (found by the synthetic dossier test, SYN-01). Layout mode places text by position, so a label and its
    value, or the cells of one table row, stay on one line. Runs of spaces are collapsed to two spaces."""
    try:
        txt = page.extract_text(extraction_mode="layout") or ""
    except Exception:
        txt = ""
    lines = [re.sub(r"[ \t]{2,}", "  ", ln).strip() for ln in txt.splitlines()]
    txt = "\n".join(ln for ln in lines if ln)
    if len(txt) < MIN_PAGE_CHARS:  # unusual PDFs: fall back to plain extraction
        try:
            txt = (page.extract_text() or "").strip()
        except Exception:
            txt = ""
    return txt


def extract_text(data: bytes, ext: str, keep_images: bool = False, max_image_pages: int = 5) -> ExtractionResult:
    res = ExtractionResult(ocr_available=ocr_available())
    if ext == "pdf":
        reader = PdfReader(io.BytesIO(data))
        for i, page in enumerate(reader.pages):
            txt = pdf_page_text(page)
            if len(txt) >= MIN_PAGE_CHARS:
                res.pages.append(PageText(i + 1, txt, "pdf_text"))
                continue
            png = render_pdf_page(data, i)
            if keep_images and len(res.page_images) < max_image_pages:
                res.page_images.append(png)
            ocr = ocr_png(png) if res.ocr_available else ""
            res.pages.append(PageText(i + 1, ocr, "ocr" if ocr else "none"))
    else:
        if keep_images:
            res.page_images.append(data)
        ocr = ocr_png(data) if res.ocr_available else ""
        res.pages.append(PageText(1, ocr, "ocr" if ocr else "none"))
    return res
