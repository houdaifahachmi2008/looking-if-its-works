from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from ..deps import OrgContext, require_feature
from ..models import ComplianceRule, Contract, ContractTemplate, Vehicle
from ..serializers import iso
from ..services.compliance_engine import ComplianceContext, evaluate_rules, unidentified_doc_ids
from ..services.events import audit, usage
from ..services.normalize import format_be_plate
from ..services.pdf import contract_pdf, render_contract_text
from ..services.pipeline import load_vehicle_inputs, org_dict, vehicle_dict
from ..i18n import doc_type_label, render_finding
from .vehicles import get_vehicle, lang_of

router = APIRouter(prefix="/api", tags=["contracts"])
EDITABLE_KEYS = {"buyer_name", "buyer_address", "buyer_email", "buyer_phone", "buyer_type", "seller_name", "seller_address",
                 "seller_enterprise_number", "seller_vat_number", "brand", "model", "version", "vin", "registration_number",
                 "first_registration_date", "mileage_km", "fuel_type", "transmission", "price", "deposit", "payment_method",
                 "delivery_date", "delivery_place", "documents_handed_over", "warranty_months", "warranty_terms",
                 "special_conditions", "contract_date", "contract_number"}


def template_out(t: ContractTemplate) -> dict:
    return {"id": str(t.id), "name": t.name, "language": t.language, "version": t.version,
            "legal_review_status": t.legal_review_status, "is_platform": t.organisation_id is None, "body": t.body}


@router.get("/contract-templates")
def templates(ctx: OrgContext = Depends(require_feature("contracts"))):
    rows = ctx.db.scalars(select(ContractTemplate).where(ContractTemplate.is_active.is_(True),
                                                         or_(ContractTemplate.organisation_id.is_(None),
                                                             ContractTemplate.organisation_id == ctx.org_id))).all()
    return [template_out(t) for t in rows]


def contract_out(c: Contract, tpl: ContractTemplate | None, issues: list | None = None) -> dict:
    return {"id": str(c.id), "vehicle_id": str(c.vehicle_id), "number": c.number, "language": c.language, "status": c.status,
            "version": c.version, "data": c.data, "template": template_out(tpl) if tpl else None,
            "preview": render_contract_text(tpl.body, c.data) if tpl else None, "issues": issues or [],
            "created_at": iso(c.created_at), "updated_at": iso(c.updated_at)}


def _issues(ctx: OrgContext, c: Contract, lang: str) -> list:
    v = ctx.db.get(Vehicle, c.vehicle_id)
    docs, _, fields, doc_types = load_vehicle_inputs(ctx.db, v)
    rules = ctx.db.scalars(select(ComplianceRule).where(ComplianceRule.is_current.is_(True))).all()
    out = []
    for rule, f in evaluate_rules(rules, ComplianceContext(vehicle_dict(v), org_dict(ctx.org), doc_types, fields, contract=c.data,
                                                       unidentified_doc_ids=unidentified_doc_ids(docs)), {"contract"}):
        out.append({"severity": f.severity, **render_finding(f.code, f.params, lang), "rule_code": rule.code,
                    "legal_source": rule.legal_source, "legal_review_status": rule.legal_review_status})
    return out


class NewContract(BaseModel):
    template_id: str
    buyer_type: str = Field(default="consumer", pattern="^(consumer|business)$")


@router.post("/vehicles/{vehicle_id}/contracts", status_code=201)
def create_contract(vehicle_id: str, body: NewContract, ctx: OrgContext = Depends(require_feature("contracts"))):
    v = get_vehicle(ctx, vehicle_id)
    tpl = ctx.db.scalars(select(ContractTemplate).where(ContractTemplate.id == body.template_id,
                                                        or_(ContractTemplate.organisation_id.is_(None),
                                                            ContractTemplate.organisation_id == ctx.org_id))).first()
    if not tpl:
        raise HTTPException(404, "template_not_found")
    o = ctx.org
    n = (ctx.db.scalar(select(func.count(Contract.id)).where(Contract.organisation_id == ctx.org_id)) or 0) + 1
    _, _, _, doc_types = load_vehicle_inputs(ctx.db, v)
    data = {
        "contract_number": f"VK-{date.today().year}-{n:04d}", "contract_date": date.today().strftime("%d/%m/%Y"),
        "seller_name": o.legal_name or o.name, "seller_address": ", ".join(x for x in [o.address_line, f"{o.postal_code or ''} {o.city or ''}".strip()] if x),
        "seller_enterprise_number": o.enterprise_number, "seller_vat_number": o.vat_number,
        "buyer_type": body.buyer_type, "brand": v.brand, "model": v.model, "version": v.version, "vin": v.vin,
        "registration_number": format_be_plate(v.registration_number), "mileage_km": v.mileage_km,
        "first_registration_date": v.first_registration_date.strftime("%d/%m/%Y") if v.first_registration_date else None,
        "fuel_type": v.fuel_type, "transmission": v.transmission,
        "price": f"{float(v.sale_price):,.2f}".replace(",", " ") if v.sale_price is not None else None,
        "documents_handed_over": ", ".join(doc_type_label(dt, tpl.language) for dt in sorted(doc_types)) or None,
        "warranty_months": None, "warranty_terms": None,  # deliberately not pre-filled: the dealer must state the warranty
    }
    c = Contract(organisation_id=ctx.org_id, vehicle_id=v.id, template_id=tpl.id, number=data["contract_number"],
                 language=tpl.language, data=data, created_by=ctx.user.id)
    ctx.db.add(c)
    ctx.db.flush()
    usage(ctx.db, ctx.org_id, "contract")
    audit(ctx.db, ctx.org_id, ctx.user.id, "contract.created", "contract", c.id, v.id, {"number": c.number})
    ctx.db.commit()
    return contract_out(c, tpl, _issues(ctx, c, lang_of(ctx, None)))


@router.get("/contracts")
def list_contracts(vehicle_id: str | None = None, ctx: OrgContext = Depends(require_feature("contracts"))):
    q = select(Contract, Vehicle).join(Vehicle, Vehicle.id == Contract.vehicle_id).where(Contract.organisation_id == ctx.org_id)
    if vehicle_id:
        q = q.where(Contract.vehicle_id == vehicle_id)
    rows = ctx.db.execute(q.order_by(Contract.created_at.desc()).limit(200)).all()
    return [{"id": str(c.id), "number": c.number, "status": c.status, "language": c.language, "version": c.version,
             "buyer_name": c.data.get("buyer_name"), "created_at": iso(c.created_at),
             "vehicle": {"id": str(v.id), "reference": v.reference, "label": " ".join(x for x in [v.brand, v.model] if x)}}
            for c, v in rows]


def _get(ctx: OrgContext, cid: str) -> Contract:
    c = ctx.db.scalars(select(Contract).where(Contract.id == cid, Contract.organisation_id == ctx.org_id)).first()
    if not c:
        raise HTTPException(404, "not_found")
    return c


@router.get("/contracts/{cid}")
def get_contract(cid: str, ctx: OrgContext = Depends(require_feature("contracts"))):
    c = _get(ctx, cid)
    return contract_out(c, ctx.db.get(ContractTemplate, c.template_id) if c.template_id else None, _issues(ctx, c, lang_of(ctx, None)))


class ContractPatch(BaseModel):
    data: dict | None = None
    status: str | None = Field(default=None, pattern="^(draft|final|void)$")


@router.patch("/contracts/{cid}")
def update_contract(cid: str, body: ContractPatch, ctx: OrgContext = Depends(require_feature("contracts"))):
    c = _get(ctx, cid)
    if c.status != "draft" and body.data:
        raise HTTPException(409, "contract_not_editable")
    if body.data:
        unknown = set(body.data) - EDITABLE_KEYS
        if unknown:
            raise HTTPException(422, f"unknown_fields:{','.join(sorted(unknown))}")
        clean = {k: (str(v)[:2000] if v is not None else None) for k, v in body.data.items()}
        c.data = {**c.data, **clean}
        c.version += 1
    if body.status:
        c.status = body.status
    audit(ctx.db, ctx.org_id, ctx.user.id, "contract.updated", "contract", c.id, c.vehicle_id,
          {"status": c.status, "fields": sorted((body.data or {}).keys()), "version": c.version})
    ctx.db.commit()
    return get_contract(cid, ctx)


@router.get("/contracts/{cid}/pdf")
def contract_download(cid: str, ctx: OrgContext = Depends(require_feature("contracts"))):
    c = _get(ctx, cid)
    tpl = ctx.db.get(ContractTemplate, c.template_id)
    pdf = contract_pdf(tpl.body, c.data, ctx.org.name, c.language, tpl.legal_review_status)
    audit(ctx.db, ctx.org_id, ctx.user.id, "contract.pdf_generated", "contract", c.id, c.vehicle_id)
    ctx.db.commit()
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{c.number}.pdf"'})
