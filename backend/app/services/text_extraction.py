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


def _run_tesseract(png: bytes, psm: str = "3") -> str:
    import os
    s = get_settings()
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        f.write(png)
        f.flush()
        try:
            r = subprocess.run([s.tesseract_cmd, f.name, "stdout", "-l", s.ocr_languages, "--psm", psm],
                               capture_output=True, timeout=120, env=env)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return ""
    return r.stdout.decode("utf-8", "ignore").strip()


def _otsu_threshold(gray_img) -> int:
    """Fast 256-bin Otsu threshold in pure Python (no numpy/opencv required)."""
    hist = gray_img.histogram()[:256]
    total = sum(hist)
    if total == 0:
        return 128
    sum_total = sum(i * h for i, h in enumerate(hist))
    sum_b = 0.0
    w_b = 0
    max_var = -1.0
    best_t = 128
    for t in range(256):
        w_b += hist[t]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * hist[t]
        m_b = sum_b / w_b
        m_f = (sum_total - sum_b) / w_f
        var_between = w_b * w_f * (m_b - m_f) ** 2
        if var_between > max_var:
            max_var = var_between
            best_t = t
    return best_t


def _img_to_png(img) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def preprocess_scan_variants(data: bytes) -> list[bytes]:
    """Generate enhanced grayscale + despeckled binary variants for degraded photos and low-res scans."""
    from PIL import Image, ImageFilter, ImageOps
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img).convert("L")
    except Exception:
        return []
    # Upscale only genuinely low-res images; cap very large ones for speed
    if img.width < 1200:
        scale = min(2.5, 1600.0 / max(1, img.width))
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.Resampling.LANCZOS)
    elif img.width > 2200:
        scale = 2000.0 / img.width
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.Resampling.LANCZOS)
    denoised = img.filter(ImageFilter.MedianFilter(size=3))
    enhanced = ImageOps.autocontrast(denoised, cutoff=1).filter(ImageFilter.UnsharpMask(radius=2, percent=150, threshold=3))
    t = _otsu_threshold(enhanced)
    # Keep threshold below noisy white background so binarization does not create salt-and-pepper speckles
    thr = min(185, max(120, t - 20))
    binarized = enhanced.point(lambda p, th=thr: 255 if p > th else 0, mode="1").convert("L")
    binarized = binarized.filter(ImageFilter.MedianFilter(size=3))
    return [_img_to_png(enhanced), _img_to_png(binarized)]


def ocr_png(png: bytes) -> str:
    """Run Tesseract OCR, falling back to image preprocessing (upscale/denoise/contrast/binarize)
    when the initial pass returns empty or low-quality text."""
    best = _run_tesseract(png, psm="3")
    best_score = (text_quality(best), len(best))
    if best_score[0] >= 0.70 and best_score[1] >= 100:
        return best
    variants = preprocess_scan_variants(png)
    for variant in variants:
        cand = _run_tesseract(variant, psm="3")
        score = (text_quality(cand), len(cand))
        if score > best_score:
            best, best_score = cand, score
        if best_score[0] >= 0.75 and best_score[1] >= 120:
            return best
    return best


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
