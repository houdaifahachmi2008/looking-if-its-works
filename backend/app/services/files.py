"""Upload validation. Uploaded files are untrusted: we check magic bytes (not the client-sent type),
size, PDF structure (no encryption, no active content, page limit) and re-encode images."""
import hashlib
import io
import re
from dataclasses import dataclass

from PIL import Image
from pypdf import PdfReader

from ..config import get_settings

Image.MAX_IMAGE_PIXELS = 60_000_000  # decompression-bomb guard

ALLOWED = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg"}
PDF_ACTIVE_CONTENT = [b"/JavaScript", b"/JS ", b"/Launch", b"/EmbeddedFile", b"/RichMedia", b"/XFA"]
# Checked on the parsed object graph (names are #-unescaped and object streams decompressed by pypdf),
# so obfuscated variants such as /J#61vaScript are caught too.
_BAD_KEYS = {"/JS", "/JavaScript", "/Launch", "/EmbeddedFile", "/EmbeddedFiles", "/RichMedia", "/XFA", "/AA"}
_BAD_ACTIONS = {"/JavaScript", "/Launch", "/ImportData", "/SubmitForm", "/Rendition", "/GoToE", "/RichMediaExecute"}
_MAX_NODES = 50_000


def _has_active_content(reader) -> bool:
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject
    stack, seen, n = [reader.trailer], set(), 0
    while stack:
        obj = stack.pop()
        if isinstance(obj, IndirectObject):
            key = (obj.idnum, obj.generation)
            if key in seen:
                continue
            seen.add(key)
            try:
                obj = obj.get_object()
            except Exception:
                continue
        n += 1
        if n > _MAX_NODES:
            return True  # refuse pathological files rather than scanning forever
        if isinstance(obj, DictionaryObject):
            for k, v in obj.items():
                if k in _BAD_KEYS:
                    return True
                if k == "/S" and str(v) in _BAD_ACTIONS:
                    return True
                if k in ("/Parent", "/P"):  # back-references: already reachable from the root
                    continue
                stack.append(v)
        elif isinstance(obj, ArrayObject):
            stack.extend(obj)
    return False


class FileRejected(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass
class ValidatedFile:
    data: bytes
    ext: str
    mime_type: str
    sha256: str
    page_count: int | None
    safe_name: str


def safe_filename(name: str) -> str:
    name = (name or "upload").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .") or "upload"
    return name[:150]


def sniff(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    return None


def validate_upload(data: bytes, filename: str, allow_images: bool = True) -> ValidatedFile:
    s = get_settings()
    if not data:
        raise FileRejected("empty_file")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise FileRejected("file_too_large")
    ext = sniff(data)
    if ext is None or (ext != "pdf" and not allow_images):
        raise FileRejected("unsupported_file_type")
    page_count = None
    if ext == "pdf":
        for marker in PDF_ACTIVE_CONTENT:
            if marker in data:
                raise FileRejected("pdf_active_content")
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise FileRejected("pdf_encrypted")
            page_count = len(reader.pages)
            if _has_active_content(reader):
                raise FileRejected("pdf_active_content")
        except FileRejected:
            raise
        except Exception:
            raise FileRejected("pdf_corrupt")
        if page_count == 0:
            raise FileRejected("pdf_corrupt")
        if page_count > s.max_pdf_pages:
            raise FileRejected("pdf_too_many_pages")
    else:
        try:
            with Image.open(io.BytesIO(data)) as im:
                im.verify()
            with Image.open(io.BytesIO(data)) as im:
                im = im.convert("RGB") if im.mode not in ("RGB", "L") else im
                out = io.BytesIO()
                # Re-encode: strips metadata (EXIF/GPS) and any trailing payloads
                im.save(out, format="PNG" if ext == "png" else "JPEG", quality=92)
                data = out.getvalue()
        except Image.DecompressionBombError:
            raise FileRejected("image_too_large")
        except Exception:
            raise FileRejected("image_corrupt")
        page_count = 1
    base = safe_filename(filename)
    if not base.lower().endswith(("." + ext, ".jpeg")):
        base = f"{base}.{ext}"
    return ValidatedFile(data=data, ext=ext, mime_type=ALLOWED[ext], sha256=hashlib.sha256(data).hexdigest(),
                         page_count=page_count, safe_name=base)
