"""Data minimisation before text is sent to an AI provider."""
import re

PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,4})?\b")),
    # Belgian national register number: YY.MM.DD-XXX.CC
    ("NATIONAL_ID", re.compile(r"\b\d{2}[.\s]?\d{2}[.\s]?\d{2}[-\s]?\d{3}[.\s]?\d{2}\b")),
    ("PHONE", re.compile(r"(?<![\w])(?:\+32|0032|0)\s?[1-9](?:[\s./-]?\d){7,8}(?!\d)")),
]


def redact(text: str) -> tuple[str, dict[str, int]]:
    counts: dict[str, int] = {}
    for label, rx in PATTERNS:
        text, n = rx.subn(f"[{label}_REDACTED]", text)
        if n:
            counts[label] = n
    return text, counts
