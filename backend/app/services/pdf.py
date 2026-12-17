"""PDF generation: vehicle compliance report and sales contract."""
import io
import re
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..i18n import doc_type_label, field_label, render_finding, t

NAVY = colors.HexColor("#0B1B33")
BLUE = colors.HexColor("#2563EB")
GREY = colors.HexColor("#64748B")
LIGHT = colors.HexColor("#F1F5F9")
SEV_COLORS = {"critical": colors.HexColor("#DC2626"), "warning": colors.HexColor("#D97706"),
              "info": colors.HexColor("#2563EB"), "verified": colors.HexColor("#059669")}
SEV_ORDER = {"critical": 0, "warning": 1, "info": 2, "verified": 3}


def _styles():
    ss = getSampleStyleSheet()
    base = ParagraphStyle("base", parent=ss["Normal"], fontName="Helvetica", fontSize=9, leading=12, textColor=colors.black)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=7.5, leading=10, textColor=GREY),
        "h1": ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=NAVY),
        "h2": ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=12, leading=16, textColor=NAVY,
                             spaceBefore=10, spaceAfter=4),
        "bold": ParagraphStyle("bold", parent=base, fontName="Helvetica-Bold"),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8, leading=10, alignment=TA_LEFT),
    }


def _esc(s) -> str:
    return (str(s) if s is not None else "–").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _table(rows, widths, header=True):
    tbl = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [("FONT", (0, 0), (-1, -1), "Helvetica", 8), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
             ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                  ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8)]
    tbl.setStyle(TableStyle(style))
    return tbl


def _footer(org_name: str, lang: str):
    def draw(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(NAVY)
        canvas.rect(0, A4[1] - 12 * mm, A4[0], 12 * mm, fill=1, stroke=0)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawString(15 * mm, A4[1] - 8 * mm, "AutoCheck AI")
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(A4[0] - 15 * mm, A4[1] - 8 * mm, org_name[:80])
        canvas.setFillColor(GREY)
        canvas.setFont("Helvetica", 7)
        canvas.drawString(15 * mm, 8 * mm, f"{t('generated_on', lang)} {datetime.now().strftime('%d/%m/%Y %H:%M')}")
        canvas.drawRightString(A4[0] - 15 * mm, 8 * mm, f"{doc.page}")
        canvas.restoreState()
    return draw


def vehicle_report(vehicle: dict, org: dict, documents: list[dict], fields: list[dict], findings: list[dict],
                   lang: str, advanced: bool = False) -> bytes:
    st = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=20 * mm, bottomMargin=15 * mm,
                            title=f"AutoCheck AI – {vehicle.get('reference')}")
    el = []
    title = " ".join(str(x) for x in [vehicle.get("brand"), vehicle.get("model"), vehicle.get("version")] if x) or vehicle.get("reference")
    el += [Paragraph(t("report_title", lang), st["h1"]), Paragraph(_esc(title), st["h2"]),
           Paragraph(f"{_esc(vehicle.get('reference'))} · {t('dealer', lang)}: {_esc(org.get('legal_name') or org.get('name'))}"
                     + (f" · {_esc(org.get('enterprise_number'))}" if org.get("enterprise_number") else ""), st["small"]),
           Spacer(1, 6)]

    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in SEV_ORDER}
    summary = [[Paragraph(f"<font color='{SEV_COLORS[s].hexval().replace('0x', '#')}'><b>{counts[s]}</b></font><br/>{t(s, lang)}", st["cell"])
                for s in SEV_ORDER]]
    sm = Table(summary, colWidths=[45 * mm] * 4)
    sm.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("BOX", (0, 0), (-1, -1), 0.25, GREY),
                            ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.white), ("TOPPADDING", (0, 0), (-1, -1), 6),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    el += [Paragraph(t("summary", lang), st["h2"]), sm]

    el.append(Paragraph(t("vehicle_data", lang), st["h2"]))
    vrows = [[field_label(k, lang), _esc(vehicle.get(k))] for k in
             ("brand", "model", "version", "vin", "registration_number", "first_registration_date", "manufacturing_year",
              "mileage_km", "fuel_type", "transmission", "engine_power_kw", "sale_price")]
    el.append(_table([[Paragraph(a, st["bold"]), Paragraph(b, st["cell"])] for a, b in vrows], [55 * mm, 125 * mm], header=False))

    el.append(Paragraph(t("findings", lang), st["h2"]))
    crit = [f for f in findings if f["category"] != "compliance"]
    if not crit:
        el.append(Paragraph(t("no_findings", lang), st["base"]))
    for f in sorted(crit, key=lambda x: SEV_ORDER[x["severity"]]):
        el.append(_finding_block(f, lang, st))

    comp = [f for f in findings if f["category"] == "compliance"]
    if comp:
        el.append(Paragraph(t("compliance", lang), st["h2"]))
        rows = [[t("status", lang), t("findings", lang), t("source", lang)]]
        for f in sorted(comp, key=lambda x: SEV_ORDER[x["severity"]]):
            r = render_finding(f["code"], f["params"], lang)
            pend = f["params"].get("legal_review_status") == "pending_legal_review"
            rows.append([Paragraph(f"<font color='{_hex(SEV_COLORS[f['severity']])}'><b>{t(f['severity'], lang)}</b></font>", st["cell"]),
                         Paragraph(f"<b>{_esc(r['title'])}</b><br/>{_esc(r['description'])}", st["cell"]),
                         Paragraph(_esc(f["params"].get("legal_source")) + (f"<br/><i>{t('rule_status_pending', lang)}</i>" if pend else ""), st["small"])])
        el.append(_table(rows, [25 * mm, 95 * mm, 60 * mm]))

    el.append(Paragraph(t("documents", lang), st["h2"]))
    rows = [[t("file", lang), t("type", lang), t("status", lang)]]
    for d in documents:
        rows.append([Paragraph(_esc(d["original_filename"]), st["cell"]), Paragraph(doc_type_label(d.get("doc_type"), lang), st["cell"]),
                     Paragraph(_esc(d["processing_status"]), st["cell"])])
    el.append(_table(rows, [90 * mm, 55 * mm, 35 * mm]))

    if fields:
        el.append(Paragraph(t("extracted_data", lang), st["h2"]))
        rows = [[t("field", lang), t("value", lang), t("source", lang), t("page", lang), t("confidence", lang), t("status", lang)]]
        for f in fields:
            rows.append([Paragraph(field_label(f["field_name"], lang), st["cell"]), Paragraph(_esc(f["display_value"]), st["cell"]),
                         Paragraph(_esc(f["document_name"]), st["cell"]), str(f.get("page_number") or "–"),
                         f"{int(float(f['confidence']) * 100)}%", Paragraph(t(f["verification_status"], lang), st["cell"])])
        el.append(_table(rows, [35 * mm, 45 * mm, 45 * mm, 12 * mm, 18 * mm, 25 * mm]))

    el += [Spacer(1, 10), Paragraph(_esc(t("disclaimer", lang)), st["small"])]
    doc.build(el, onFirstPage=_footer(org.get("name") or "", lang), onLaterPages=_footer(org.get("name") or "", lang))
    return buf.getvalue()


def _hex(c) -> str:
    return "#" + c.hexval()[2:]


def _finding_block(f: dict, lang: str, st) -> KeepTogether:
    r = render_finding(f["code"], f["params"], lang)
    color = _hex(SEV_COLORS[f["severity"]])
    parts = [Paragraph(f"<font color='{color}'><b>[{t(f['severity'], lang).upper()}]</b></font> <b>{_esc(r['title'])}</b>", st["base"]),
             Paragraph(_esc(r["description"]), st["base"])]
    if f.get("conflicting_values"):
        vals = "; ".join(f"{_esc(c.get('value'))} ({_esc(', '.join(c.get('sources', [])))})" for c in f["conflicting_values"])
        parts.append(Paragraph(f"<i>{vals}</i>", st["small"]))
    refs = f.get("source_refs") or []
    if refs:
        locs = list(dict.fromkeys(f"{r['document_name']} p.{r['page']}" if r.get("page") else r["document_name"] for r in refs))
        parts.append(Paragraph(f"{t('source', lang)}: {_esc(', '.join(locs))}", st["small"]))
    elif f.get("source_names"):
        parts.append(Paragraph(f"{t('source', lang)}: {_esc(', '.join(f['source_names']))}", st["small"]))
    parts.append(Paragraph(f"<b>{t('action', lang)}:</b> {_esc(r['recommended_action'])}", st["base"]))
    parts.append(Spacer(1, 6))
    return KeepTogether(parts)


PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")


def render_contract_text(body: str, data: dict) -> str:
    return PLACEHOLDER.sub(lambda m: str(data.get(m.group(1)) or "…………"), body)


def contract_pdf(body: str, data: dict, org_name: str, lang: str, legal_review_status: str) -> bytes:
    st = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=22 * mm, bottomMargin=15 * mm,
                            title=f"Contract {data.get('contract_number', '')}")
    el = []
    if legal_review_status != "reviewed":
        warn = Table([[Paragraph(f"<b>{_esc(t('draft_contract_notice', lang))}</b>", st["cell"])]], colWidths=[174 * mm])
        warn.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FEF3C7")),
                                  ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D97706"))]))
        el += [warn, Spacer(1, 8)]
    first = True
    for line in render_contract_text(body, data).splitlines():
        if line.startswith("# "):
            el.append(Paragraph(_esc(line[2:]), st["h1"] if first else st["h2"]))
            first = False
        elif line.strip():
            el.append(Paragraph(_esc(line), st["base"]))
        else:
            el.append(Spacer(1, 4))
    doc.build(el, onFirstPage=_footer(org_name, lang), onLaterPages=_footer(org_name, lang))
    return buf.getvalue()
