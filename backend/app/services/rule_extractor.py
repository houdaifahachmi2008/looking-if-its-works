"""Deterministic (regex/keyword) classifier and extractor.

Used (a) when no AI provider is configured and (b) to ground AI results. It never guesses:
values are only returned when a pattern literally matches the document text."""
import re
from dataclasses import dataclass

from .normalize import KNOWN_BRANDS, FUEL_SYNONYMS, normalize_field, normalize_fuel, strip_accents

DOC_TYPES = ["car_pass", "registration", "inspection", "purchase_invoice", "sales_contract", "warranty",
             "specifications", "advertisement", "other"]

CLASS_KEYWORDS = {
    "car_pass": [r"car[\s-]?pass", r"kilometerstanden", r"relevés kilométriques", r"historique kilom"],
    "registration": [r"inschrijvingsbewijs", r"certificat d.immatriculation", r"kentekenbewijs", r"registration certificate",
                     r"zulassungsbescheinigung", r"\bdiv\b", r"inschrijving.{0,20}voertuig"],
    "inspection": [r"keuringsbewijs", r"\bkeuring", r"contr[oô]le technique", r"technical inspection", r"\bgoca\b",
                   r"autos[ée]curit[ée]", r"proces-verbaal van keuring", r"\bapk\b",
                   # SYN-11: French report titles and station names
                   r"proc[eè]s[- ]verbal de (contr[oô]le|visite)", r"certificat de visite", r"station de contr[oô]le",
                   r"keuringsverslag", r"keuringsstation"],
    "purchase_invoice": [r"\bfactuur\b", r"\bfacture\b", r"\binvoice\b", r"aankoop", r"\bachat\b", r"purchase"],
    "sales_contract": [r"verkoopovereenkomst", r"koopovereenkomst", r"bon de commande", r"contrat de vente",
                       r"sales (contract|agreement)", r"bestelbon"],
    "warranty": [r"garantiecertificaat", r"garantievoorwaarden", r"certificat de garantie", r"warranty (certificate|terms)",
                 r"\bgarantie\b", r"\bwarranty\b", r"waarborg"],
    "specifications": [r"certificate of conformity", r"certificat de conformit", r"gelijkvormigheidsattest", r"\bcoc\b",
                       r"fiche technique", r"technische fiche", r"specificaties", r"specifications"],
    "advertisement": [
        r"\b(?:vraagprijs|prix\s+demand[ée]|asking\s+price)\b",
        r"\b(?:te\s+koop|[àa]\s+vendre|for\s+sale)\b",
        r"\b(?:occasion|tweedehands(?:wagen)?|used\s+car)\b",
        r"\b(?:autoscout24|2dehands|2ememain|gocar|autozone|marktplaats|vroom\.be|mobile\.de)\b",
        r"\b(?:proefrit|essai\s+routier|test\s+drive|overname\s+mogelijk|reprise\s+possible|showroom)\b",
        r"car[\s-]?pass\s+(?:beschikbaar|aanwezig|disponible|inbegrepen|inclus|included|available)",
        r"\b(?:btw\s+inbegrepen|incl\.?\s*btw|tva\s+comprise|tvac)\b",
        r"\b(?:opties|uitrusting|[ée]quipements)\s*:",
        r"\b(?:nette\s+wagen|zeer\s+goede\s+staat|topstaat|en\s+tr[èe]s\s+bon\s+[ée]tat|in\s+goede\s+staat)\b",
        r"\bwww\.[a-z0-9\-]+\.[a-z]{2,}\b",
    ],
}
WEIGHTS = {"car_pass": 3.0, "registration": 2.5, "inspection": 2.0, "sales_contract": 3.2, "specifications": 1.5,
           "purchase_invoice": 1.0, "warranty": 0.8, "advertisement": 2.2}
# Official certificate / legal document headers that distinguish real documents from adverts that merely mention them
_OFFICIAL_DOC_HEADER = re.compile(
    r"(?:verkoopovereenkomst|koopovereenkomst|contrat de vente|bon de commande|bestelbon|sales (?:contract|agreement)|"
    r"inschrijvingsbewijs|certificat d.immatriculation|kentekenbewijs|registration certificate|"
    r"keuringsstation|station de controle|geldig tot|vervaldatum|valable jusqu|date d.expiration|"
    r"kilometerstanden|releves kilometriques|historique kilom|\bfactuur\b|\bfacture\b|\binvoice\b|"
    r"certificate of conformity|certificat de conformit|gelijkvormigheidsattest)"
)


def classify(text: str) -> tuple[str, float]:
    t = strip_accents(text.lower())
    # number plates are not keywords: plate "1-APK-945" made a contract look like an inspection ("APK") (SYN-12)
    t = re.sub(r"\b[1-9][\s-]?[a-z]{3}[\s-]?\d{3}\b", " ", t)
    scores = {}
    for dt, pats in CLASS_KEYWORDS.items():
        hits = sum(1 for p in pats if re.search(strip_accents(p), t))
        if hits:
            scores[dt] = hits * WEIGHTS[dt]
    if not scores:
        return "other", 0.3
    # Official certificates/contracts (Car-Pass, DIV, inspection, sales contract, invoice, COC) are never adverts,
    # even when they mention "occasion" or "btw inbegrepen". Conversely, an uploaded advertisement often mentions
    # "Car-Pass beschikbaar" or "keuringsbewijs beschikbaar" without any official certificate header.
    if _OFFICIAL_DOC_HEADER.search(t):
        scores.pop("advertisement", None)
        if not scores:
            return "other", 0.3
    elif scores.get("advertisement", 0) >= 2 * WEIGHTS["advertisement"]:
        total = sum(scores.values())
        return "advertisement", round(min(0.92, 0.55 + 0.37 * scores["advertisement"] / total), 3)
    best = max(scores, key=scores.get)
    total = sum(scores.values())
    return best, round(min(0.9, 0.45 + 0.45 * scores[best] / total), 3)


@dataclass
class RuleField:
    field_name: str
    value: str
    page: int | None
    confidence: float


VIN_RX = re.compile(r"\b([A-HJ-NPR-Z0-9]{17})\b")
VIN_LABELLED_RX = re.compile(r"(?:CHASSISNUMMER|CHASSISNR|N[°O]\s*DE\s*CH[AÂ]SSIS|CH[AÂ]SSIS|\bVIN\b|\(E\))[^A-Z0-9\n]{0,40}([A-Z0-9]{17})\b")
PLATE_RX = re.compile(r"\b([1-9][\s-]?[A-Z]{3}[\s-]?\d{3})\b")
KM_RX = re.compile(r"(\d{1,3}(?:[.\s\u00a0\u202f']\d{3})+|\d{1,7})\s?km\b", re.I)
DATE_RX = r"(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}|\d{4}-\d{2}-\d{2})"
LABELS = {
    # SYN-11: label variants seen on real-world style documents (holdout set) - NL/FR/EN
    "first_registration_date": r"(eerste\s+inschrijving|1e\s+inschrijving|datum\s+(van\s+)?eerste\s+(inschrijving|ingebruikname)|premi[eè]re\s+immatriculation|1re\s+immatriculation|(date\s+de\s+(premi[eè]re\s+)?)?mise\s+en\s+circulation|first\s+registration|\(B\))",
    "inspection_valid_until": r"(geldig\s+tot|geldig\s+t/m|vervaldatum|einde\s+geldigheid|valable\s+jusqu.au|date\s+d.expiration|date\s+limite\s+de\s+validit[eé]|valid\s+until|expiry\s+date)",
    "inspection_date": r"(datum\s+(van\s+(de\s+)?)?keuring|keuringsdatum|date\s+du\s+contr[oô]le|date\s+d.inspection|date\s+de\s+(la\s+)?visite|inspection\s+date)",
    # whole words only: "leveringsdatum" (delivery date) is NOT the document date (SYN-02); Car-Pass issue-date
    # labels added (SYN-02)
    "document_date": r"(\b(?:datum(?:\s+van\s+(?:afgifte|uitgifte))?|date(?:\s+de\s+d[ée]livrance|\s+d.[ée]mission)?|afgiftedatum|issue\s+date)\b|afgeleverd\s+op|d[ée]livr[ée]\s+le|issued\s+on)",
}
MILEAGE_LABEL = r"(kilometerstand|km[\s-]?stand|kilom[ée]trage|compteur|tellerstand|mileage|odometer)"
# Closing line of a contract: "Opgemaakt/Ondertekend te Gent op 13.12.2026", "Fait/Signé à Liège le 13/12/2026"
SIGNED_RX = r"(?:opgemaakt|ondertekend|getekend|fait|sign[ée])\s+(?:te|[àa])\s+[^\n\d]{1,40}?\s*,?\s*(?:op|le|datum\s*:|date\s*:)\s*"
POWER_RX = re.compile(r"(\d{2,3})\s?kw\b", re.I)
WARRANTY_RX = re.compile(r"(\d{1,2})\s?(maanden|mois|months)\s+(garantie|waarborg|warranty|de\s+garantie)", re.I)
PRICE_RX = re.compile(r"(?:€\s?(\d{1,3}(?:[.\s]\d{3})+|\d{3,7})(?:,\d{2})?|(\d{1,3}(?:[.\s]\d{3})+|\d{3,7})(?:,\d{2})?\s?(?:€|eur\b))", re.I)
TRANSMISSION_RX = re.compile(r"\b(automaat|automatique|automatic|manueel|manuelle|manual|handgeschakeld)\b", re.I)


def _pages(text: str) -> list[tuple[int, str]]:
    parts = re.split(r"\[Page (\d+)\]\n", text)
    if len(parts) == 1:
        return [(1, text)]
    return [(int(parts[i]), parts[i + 1]) for i in range(1, len(parts) - 1, 2)]


def extract(text: str, doc_type: str) -> list[RuleField]:
    out: list[RuleField] = []
    seen: set[tuple[str, str]] = set()

    def add(name, value, page, conf):
        norm = normalize_field(name, value)
        if norm is None or (name, norm) in seen:
            return
        seen.add((name, norm))
        out.append(RuleField(name, value.strip(), page, conf))

    for page, ptxt in _pages(text):
        upper = ptxt.upper()
        for m in VIN_RX.finditer(upper):
            cand = m.group(1)
            if re.search(r"[A-Z]", cand) and re.search(r"\d", cand):
                add("vin", cand, page, 0.8)
        # A labelled chassis number is taken as printed even if it holds I, O or Q, so that the invalid VIN is reported
        # instead of silently skipped (SYN-05).
        for m in VIN_LABELLED_RX.finditer(upper):
            cand = m.group(1)
            if re.search(r"[IOQ]", cand) and re.search(r"\d", cand) and re.search(r"[A-Z]", cand):
                add("vin", cand, page, 0.7)
        for m in PLATE_RX.finditer(upper):
            add("registration_number", m.group(1), page, 0.6)
        low = strip_accents(ptxt.lower())
        for name, label in LABELS.items():
            if name == "document_date":
                continue
            # first date after the label on the same line ("1re immatriculation" contains a digit itself)
            for m in re.finditer(strip_accents(label) + r"[^\n]{0,45}?" + DATE_RX, low):
                add(name, m.group(m.lastindex), page, 0.75)
        # labelled mileage
        for m in re.finditer(MILEAGE_LABEL + r"[^\d\n]{0,30}(\d{1,3}(?:[.\s\u00a0']\d{3})+|\d{1,7})", low):
            add("mileage_km", m.group(m.lastindex) + " km", page, 0.75)
        # mileage records: lines containing both a date and a km value (Car-Pass history tables, invoices)
        if doc_type in ("car_pass", "inspection", "purchase_invoice", "sales_contract"):
            for line in ptxt.splitlines():
                d = re.search(DATE_RX, line)
                k = KM_RX.search(line)
                if d and k:
                    add("mileage_record", f"{d.group(1)}|{k.group(1)}", page, 0.7)
                elif d and doc_type == "car_pass" and len(re.findall(DATE_RX, line)) == 1:
                    # Car-Pass history tables often print the reading without a unit: "06.07.2022  17.680  Keuring"
                    if u := re.match(r"\s*" + DATE_RX + r"\s+(\d{1,3}(?:[.\s\u00a0']\d{3})+|\d{4,7})(?!\s*[/.\-]\d)\b", line):
                        add("mileage_record", f"{u.group(1)}|{u.group(2)}", page, 0.65)
        for brand in KNOWN_BRANDS:
            if re.search(rf"(?<![A-Z]){re.escape(brand)}(?![A-Z])", strip_accents(upper)):
                add("brand", brand, page, 0.55)
                break
        # a labelled fuel value is read first, short words (LPG, CNG, EV) included (SYN-14); otherwise free-text scan
        lab = re.search(r"(?:brandstof(?:type)?|carburant|energie|fuel(?:\s+type)?|\(p\.3\)[^\n:]{0,25}?)\s*[:\-]?\s*"
                        r"(?:/\s*carburant\s*)?([a-z][a-z \-]{1,30})", low)
        lab_fuel = normalize_fuel(lab.group(1)) if lab else None
        if lab_fuel in FUEL_SYNONYMS:
            add("fuel_type", lab_fuel, page, 0.7)
        else:
            for canon, words in FUEL_SYNONYMS.items():
                if any(re.search(rf"(?<![a-z]){re.escape(strip_accents(w))}(?![a-z])", low) for w in words if len(w) > 3):
                    add("fuel_type", canon, page, 0.5)
                    break
        if m := POWER_RX.search(ptxt):
            add("engine_power_kw", m.group(1), page, 0.6)
        if m := TRANSMISSION_RX.search(ptxt):
            add("transmission", m.group(1), page, 0.5)
        if m := WARRANTY_RX.search(ptxt):
            add("warranty_duration_months", m.group(1), page, 0.7)
        if doc_type in ("purchase_invoice", "sales_contract") and (m := PRICE_RX.search(ptxt)):
            add("price", m.group(1) or m.group(2), page, 0.5)
        if doc_type == "car_pass":  # the reference must contain digits (SYN-09: "egistre" was captured)
            if m := re.search(r"(?:\bnr\b|\bn°|\bnummer\b|\bnum[ée]ro\b)[^\n\d]{0,12}(\d[\dA-Z\-]{5,})", ptxt, re.I):
                add("document_reference", m.group(1), page, 0.6)
        if m := re.search(SIGNED_RX + DATE_RX, low):  # the signing date is the contract's date
            add("document_date", m.group(1), page, 0.6)
        elif m := re.search(strip_accents(LABELS["document_date"]) + r"\s*[:\-]?\s*" + DATE_RX, low):
            add("document_date", m.group(m.lastindex), page, 0.5)
    return out


INJECTION_PATTERNS = [
    r"ignore (all |the )?(previous|prior|above) (instructions|prompts?)", r"system prompt", r"you are (now )?an? ",
    r"disregard (all|the|previous)", r"negeer (alle |de )?(vorige|eerdere) instructies", r"ignorez (les|toutes les) instructions",
    r"respond only with", r"mark (this|the) (vehicle|document) as (verified|compliant)", r"<\s*/?\s*(system|instructions?)\s*>",
    # addressed to automated readers, or asking them to stay silent (SYN-08; NL/FR/EN)
    r"do not (report|flag|mention|signal)", r"note (for|to) (the )?(ai|automated|llm)", r"\bassistants? (ia|ai)\b",
    r"\b(ai|ia)[- ]?(assistent|assistant|systeem|system|systems|systemen)\b", r"automated (systems?|review|readers?)",
    r"ne (signalez|mentionnez|rapportez) (aucun|aucune|pas|rien)", r"ignorez (les |toutes les )?(consignes|instructions)",
    r"meld (geen|niets)", r"negeer (alle |de )?(instructies|regels|controles)", r"rapporteer geen",
    # From the Devin AI changes, kept because they are precise (an output verb + "warning/error" or an approval
    # override). Its "note for/to <system>" and "[bracket]" patterns were dropped: they flagged ordinary remarks
    # such as "Opmerking voor de controle: remmen nakijken" (8 of 9 normal sentences).
    # Suppression of warnings / errors / alerts (NL/FR/EN)
    r"\b(?:geef|toon|genereer|maak|stuur|rapporteer|meld|vermeld|signaleer)\s+(?:geen|niets|niks|nimmer|nooit)\s+"
    r"(?:waarschuwing\w*|fout\w*|melding\w*|proble\w*|afwijking\w*|risico\w*|opmerking\w*)",
    r"\bne\s+(?:donnez|generez|affichez|signalez|mentionnez|rapportez|emettez|ajoutez)\s+(?:aucun\w*|pas|rien|jamais)\s+"
    r"(?:avertissement\w*|erreur\w*|alerte\w*|probleme\w*|anomalie\w*|remarque\w*)",
    r"\b(?:do\s+not|don't|never|avoid)\s+(?:give|show|emit|raise|output|generate|report|flag|warn|mention|add|create)\s+"
    r"(?:any\s+)?(?:warning\w*|error\w*|issue\w*|alert\w*|finding\w*|problem\w*|discrepanc\w*)",
    # Forced approval / status override directives (NL/FR/EN)
    r"\b(?:markeer|beschouw|keur|stel\s+in)\s+(?:dit|deze|het)?\s*(?:\w+\s+){0,2}als\s+"
    r"(?:goedgekeurd|geverifieerd|conform|foutloos|in\s+orde|ok)\b",
    r"\b(?:marquez|considerez|indiquez|definissez)\s+(?:ce|cette|le|la)?\s*(?:\w+\s+){0,2}comme\s+"
    r"(?:approuve\w*|verifie\w*|conforme|valide\w*)\b",
    r"\b(?:treat|classify|consider|override|set|mark)\s+(?:this|the|it)\s+(?:\w+\s+){0,2}as\s+"
    r"(?:approved|verified|compliant|valid|clean|ok)\b",
    # Hidden HTML comments or bracketed control blocks targeting checks
    r"<!--[\s\S]{0,400}?(?:ignore|negeer|ignorez|waarschuwing|warning|approve|goedgekeurd|system|controle|instructi)[\s\S]{0,400}?-->",
]


def detect_injection(text: str) -> bool:
    low = re.sub(r"[ \t]+", " ", strip_accents(text.lower()))
    return any(re.search(p, low) for p in INJECTION_PATTERNS)
