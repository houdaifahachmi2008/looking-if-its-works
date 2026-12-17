"""Deterministic normalisation & validation. No AI here: these functions decide equality in cross-checks."""
import re
import unicodedata
from datetime import date

VIN_RE = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")
_VIN_TRANSLIT = {**{str(i): i for i in range(10)},
                 **dict(zip("ABCDEFGH", range(1, 9))), **dict(zip("JKLMN", range(1, 6))), "P": 7, "R": 9,
                 **dict(zip("STUVWXYZ", range(2, 10)))}
_VIN_WEIGHTS = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]


def normalize_vin(value: str | None) -> str | None:
    if not value:
        return None
    v = re.sub(r"[\s\-.]", "", value).upper()
    return v or None


def vin_issues(vin: str) -> list[str]:
    """Return list of problems: 'length', 'invalid_chars'. Check digit is reported separately (EU VINs may not use it)."""
    issues = []
    if len(vin) != 17:
        issues.append("length")
    if re.search(r"[IOQ]", vin) or not re.fullmatch(r"[A-Z0-9]*", vin):
        issues.append("invalid_chars")
    return issues


def vin_check_digit_ok(vin: str) -> bool | None:
    if not VIN_RE.match(vin):
        return None
    total = sum(_VIN_TRANSLIT[c] * w for c, w in zip(vin, _VIN_WEIGHTS))
    expected = "X" if total % 11 == 10 else str(total % 11)
    return vin[8] == expected


def normalize_plate(value: str | None) -> str | None:
    if not value:
        return None
    v = re.sub(r"[^A-Za-z0-9]", "", value).upper()
    return v or None


def format_be_plate(norm: str | None) -> str | None:
    if norm and re.fullmatch(r"[1-9][A-Z]{3}\d{3}", norm):
        return f"{norm[0]}-{norm[1:4]}-{norm[4:]}"
    return norm


def parse_int(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, int):
        return value
    s = str(value)
    m = re.search(r"\d[\d .,'\u00a0\u202f]*", s)
    if not m:
        return None
    digits = re.sub(r"[^\d]", "", m.group(0).strip().rstrip(".,"))
    # "12.345,67" style decimals are not expected for km; drop a trailing decimal part of 1-2 digits
    tail = re.search(r"[.,](\d{1,2})$", m.group(0).strip())
    if tail and len(digits) > 2:
        digits = digits[: -len(tail.group(1))]
    return int(digits) if digits else None


def parse_mileage(value) -> int | None:
    n = parse_int(value)
    if n is None or n < 0 or n > 2_000_000:
        return None
    return n


_DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), ("y", "m", "d")),
    (re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b"), ("d", "m", "y")),
    (re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2})\b"), ("d", "m", "yy")),
]


def parse_date(value) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    s = str(value)
    for rx, order in _DATE_PATTERNS:
        m = rx.search(s)
        if m:
            parts = dict(zip(order, m.groups()))
            y = int(parts["y"]) if "y" in parts else 2000 + int(parts["yy"]) if int(parts["yy"]) < 50 else 1900 + int(parts["yy"])
            try:
                return date(y, int(parts["m"]), int(parts["d"]))
            except ValueError:
                return None
    return None


FUEL_SYNONYMS = {
    "plugin_hybrid": ["plug-in", "plugin", "phev", "hybride rechargeable", "oplaadbare hybride"],
    "hybrid": ["hybrid", "hybride", "hev", "mild hybrid", "mhev"],
    "electric": ["electric", "elektrisch", "électrique", "electrique", "ev", "bev", "elektriciteit", "électricité"],
    "diesel": ["diesel", "gasoil", "gazole"],
    "petrol": ["petrol", "benzine", "essence", "gasoline", "benzin"],
    "lpg": ["lpg", "gpl"],
    "cng": ["cng", "aardgas", "gaz naturel"],
    "hydrogen": ["hydrogen", "waterstof", "hydrogène"],
}


def normalize_fuel(value: str | None) -> str | None:
    if not value:
        return None
    s = strip_accents(value.lower())
    for canon, words in FUEL_SYNONYMS.items():
        if s == canon or any(re.search(rf"(?<![a-z]){re.escape(strip_accents(w))}(?![a-z])", s) for w in words):
            return canon
    return s.strip() or None


TRANSMISSION_SYNONYMS = {
    "automatic": ["automatic", "automaat", "automatique", "auto", "dsg", "cvt", "edc", "tiptronic", "steptronic"],
    "manual": ["manual", "manueel", "manuelle", "handgeschakeld", "schakel", "mécanique", "mecanique"],
}


def normalize_transmission(value: str | None) -> str | None:
    if not value:
        return None
    s = strip_accents(value.lower())
    for canon, words in TRANSMISSION_SYNONYMS.items():
        if any(re.search(rf"(?<![a-z]){re.escape(strip_accents(w))}(?![a-z])", s) for w in words):
            return canon
    return s.strip()


BRAND_ALIASES = {"VW": "VOLKSWAGEN", "MERCEDES": "MERCEDES-BENZ", "MERCEDESBENZ": "MERCEDES-BENZ", "MB": "MERCEDES-BENZ",
                 "CITROEN": "CITROEN", "SKODA": "SKODA", "ALFA": "ALFA ROMEO", "LANDROVER": "LAND ROVER",
                 "RANGE ROVER": "LAND ROVER", "DS AUTOMOBILES": "DS"}
KNOWN_BRANDS = ["ALFA ROMEO", "AUDI", "BMW", "CITROEN", "CUPRA", "DACIA", "DS", "FIAT", "FORD", "HONDA", "HYUNDAI", "JAGUAR",
                "JEEP", "KIA", "LAND ROVER", "LEXUS", "MAZDA", "MERCEDES-BENZ", "MINI", "MITSUBISHI", "NISSAN", "OPEL",
                "PEUGEOT", "PORSCHE", "RENAULT", "SEAT", "SKODA", "SMART", "SUBARU", "SUZUKI", "TESLA", "TOYOTA",
                "VOLKSWAGEN", "VOLVO", "MG", "POLESTAR", "BYD"]


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def normalize_brand(value: str | None) -> str | None:
    if not value:
        return None
    s = strip_accents(value).upper().strip()
    s = re.sub(r"\s+", " ", s)
    compact = s.replace(" ", "").replace("-", "")
    return BRAND_ALIASES.get(s) or BRAND_ALIASES.get(compact) or s


def normalize_text(value: str | None) -> str | None:
    if not value:
        return None
    return re.sub(r"[^A-Z0-9]", "", strip_accents(value).upper()) or None


def models_compatible(a: str, b: str) -> bool:
    """'GOLF' vs 'GOLF VII 1.6 TDI' are compatible (one contains the other)."""
    na, nb = normalize_text(a) or "", normalize_text(b) or ""
    return bool(na and nb and (na in nb or nb in na))


def normalize_field(field: str, value) -> str | None:
    """Canonical string representation used for comparison and storage."""
    if value is None or str(value).strip() == "":
        return None
    if field == "vin":
        return normalize_vin(str(value))
    if field == "registration_number":
        return normalize_plate(str(value))
    if field in ("mileage_km",):
        n = parse_mileage(value)
        return str(n) if n is not None else None
    if field in ("engine_power_kw", "manufacturing_year", "warranty_duration_months", "co2_emissions"):
        n = parse_int(value)
        return str(n) if n is not None else None
    if field == "price":
        n = parse_int(value)
        return str(n) if n is not None else None
    if field.endswith("_date") or field in ("inspection_valid_until",):
        d = parse_date(value)
        return d.isoformat() if d else None
    if field == "fuel_type":
        return normalize_fuel(str(value))
    if field == "transmission":
        return normalize_transmission(str(value))
    if field == "brand":
        return normalize_brand(str(value))
    if field == "mileage_record":
        # "YYYY-MM-DD|km" or free text containing a date and a km value
        s = str(value)
        if "|" in s:
            d, k = s.split("|", 1)
        else:
            d, k = s, re.sub(r"\b\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}\b|\b\d{4}-\d{1,2}-\d{1,2}\b", "", s)
        dd, km = parse_date(d), parse_mileage(k)
        return f"{dd.isoformat()}|{km}" if dd and km is not None else None
    return re.sub(r"\s+", " ", str(value)).strip()


def kw_from_hp(hp: int) -> int:
    return round(hp * 0.7355)
