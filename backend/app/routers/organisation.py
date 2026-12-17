import io
import uuid
import json
import zipfile
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db, set_tenant
from ..ratelimit import client_ip
from ..deps import OrgContext, active_plan, enforce_member_limit, get_current_user, get_org_context, require_role
from ..models import (Advertisement, AIAnalysis, AuditLog, ComplianceFinding, Contract, ExtractedField, Invitation,
                      Notification, Organisation, OrganisationMember, Subscription, UsageRecord, User, Vehicle,
                      VehicleDocument)
from ..security import new_opaque_token, verify_password
from ..serializers import iso
from ..services import email as mailer
from ..services.events import audit
from ..services.storage import get_storage

router = APIRouter(prefix="/api/organisation", tags=["organisation"])

ORG_FIELDS = ("name", "legal_name", "enterprise_number", "vat_number", "address_line", "postal_code", "city", "country",
              "phone", "email", "default_language")


class OrgUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    legal_name: str | None = Field(default=None, max_length=200)
    enterprise_number: str | None = Field(default=None, max_length=32)
    vat_number: str | None = Field(default=None, max_length=32)
    address_line: str | None = Field(default=None, max_length=255)
    postal_code: str | None = Field(default=None, max_length=16)
    city: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, pattern="^[A-Z]{2}$")
    phone: str | None = Field(default=None, max_length=40)
    email: EmailStr | None = None
    default_language: str | None = Field(default=None, pattern="^(nl|fr|en)$")


class InviteIn(BaseModel):
    email: EmailStr
    role: str = Field(pattern="^(admin|employee)$")


class RoleIn(BaseModel):
    role: str = Field(pattern="^(owner|admin|employee)$")


class DeleteOrgIn(BaseModel):
    confirm_name: str
    password: str


def org_out(o: Organisation) -> dict:
    return {"id": str(o.id), **{k: getattr(o, k) for k in ORG_FIELDS}, "created_at": iso(o.created_at)}


@router.get("")
def get_org(ctx: OrgContext = Depends(get_org_context)):
    return {**org_out(ctx.org), "role": ctx.role}


@router.patch("")
def update_org(body: OrgUpdate, request: Request, ctx: OrgContext = Depends(require_role("admin"))):
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(ctx.org, k, v)
    audit(ctx.db, ctx.org_id, ctx.user.id, "organisation.updated", "organisation", ctx.org_id, details={"fields": list(changes)},
          ip=client_ip(request))
    ctx.db.commit()
    return org_out(ctx.org)


@router.get("/members")
def members(ctx: OrgContext = Depends(get_org_context)):
    rows = ctx.db.scalars(select(OrganisationMember).where(OrganisationMember.organisation_id == ctx.org_id)
                          .order_by(OrganisationMember.created_at)).all()
    return [{"id": str(m.id), "user_id": str(m.user_id), "email": m.user.email, "full_name": m.user.full_name,
             "role": m.role, "joined_at": iso(m.created_at), "last_login_at": iso(m.user.last_login_at)} for m in rows]


@router.patch("/members/{member_id}")
def change_role(member_id: str, body: RoleIn, ctx: OrgContext = Depends(require_role("owner"))):
    m = ctx.db.scalars(select(OrganisationMember).where(OrganisationMember.id == member_id,
                                                        OrganisationMember.organisation_id == ctx.org_id)).first()
    if not m:
        raise HTTPException(404, "not_found")
    if m.role == "owner" and body.role != "owner":
        owners = ctx.db.scalar(select(func.count()).where(OrganisationMember.organisation_id == ctx.org_id,
                                                          OrganisationMember.role == "owner"))
        if owners <= 1:
            raise HTTPException(400, "last_owner")
    audit(ctx.db, ctx.org_id, ctx.user.id, "member.role_changed", "member", m.id, details={"from": m.role, "to": body.role})
    m.role = body.role
    ctx.db.commit()
    return {"ok": True}


@router.delete("/members/{member_id}")
def remove_member(member_id: str, ctx: OrgContext = Depends(require_role("admin"))):
    m = ctx.db.scalars(select(OrganisationMember).where(OrganisationMember.id == member_id,
                                                        OrganisationMember.organisation_id == ctx.org_id)).first()
    if not m:
        raise HTTPException(404, "not_found")
    if m.role == "owner" or (m.role == "admin" and ctx.role != "owner"):
        raise HTTPException(403, "insufficient_role")
    audit(ctx.db, ctx.org_id, ctx.user.id, "member.removed", "member", m.id, details={"user_id": str(m.user_id)})
    ctx.db.delete(m)
    ctx.db.commit()
    return {"ok": True}


@router.get("/invitations")
def invitations(ctx: OrgContext = Depends(require_role("admin"))):
    rows = ctx.db.scalars(select(Invitation).where(Invitation.organisation_id == ctx.org_id, Invitation.accepted_at.is_(None))
                          .order_by(Invitation.created_at.desc())).all()
    return [{"id": str(i.id), "email": i.email, "role": i.role, "expires_at": iso(i.expires_at), "created_at": iso(i.created_at)}
            for i in rows]


@router.post("/invitations", status_code=201)
def invite(body: InviteIn, ctx: OrgContext = Depends(require_role("admin"))):
    plan = active_plan(ctx)
    if "multiple_employees" not in (plan.features or []):
        raise HTTPException(402, "feature_not_in_plan:multiple_employees")
    pending = ctx.db.scalar(select(func.count(Invitation.id)).where(
        Invitation.organisation_id == ctx.org_id, Invitation.accepted_at.is_(None),
        Invitation.expires_at > datetime.now(timezone.utc))) or 0
    enforce_member_limit(ctx, pending)
    email = body.email.lower()
    set_tenant(ctx.db, None, bypass=True)
    already = ctx.db.scalar(select(func.count()).select_from(OrganisationMember).join(User, User.id == OrganisationMember.user_id)
                            .where(OrganisationMember.organisation_id == ctx.org_id, User.email == email))
    set_tenant(ctx.db, ctx.org_id)
    if already:
        raise HTTPException(409, "already_member")
    raw, hashed = new_opaque_token()
    inv = Invitation(organisation_id=ctx.org_id, email=email, role=body.role, token_hash=hashed, invited_by=ctx.user.id,
                     expires_at=datetime.now(timezone.utc) + timedelta(days=7))
    ctx.db.add(inv)
    audit(ctx.db, ctx.org_id, ctx.user.id, "member.invited", "invitation", inv.id, details={"email": email, "role": body.role})
    ctx.db.commit()
    mailer.send(email, "invitation", ctx.org.default_language, org=ctx.org.name,
                link=f"{get_settings().frontend_url}/accept-invite?token={raw}")
    return {"id": str(inv.id), "email": email, "role": body.role}


@router.delete("/invitations/{inv_id}")
def revoke_invite(inv_id: str, ctx: OrgContext = Depends(require_role("admin"))):
    try:
        iid = uuid.UUID(inv_id)
    except ValueError:
        raise HTTPException(404, "not_found")
    res = ctx.db.execute(delete(Invitation).where(Invitation.id == iid, Invitation.organisation_id == ctx.org_id))
    if not res.rowcount:
        raise HTTPException(404, "not_found")
    audit(ctx.db, ctx.org_id, ctx.user.id, "member.invitation_revoked", "invitation", iid)
    ctx.db.commit()
    return {"ok": True}


@router.get("/audit-logs")
def audit_logs(limit: int = 100, offset: int = 0, vehicle_id: str | None = None,
               ctx: OrgContext = Depends(require_role("admin"))):
    q = select(AuditLog).where(AuditLog.organisation_id == ctx.org_id)
    if vehicle_id:
        q = q.where(AuditLog.vehicle_id == vehicle_id)
    rows = ctx.db.scalars(q.order_by(AuditLog.created_at.desc()).limit(min(limit, 500)).offset(offset)).all()
    names = _user_names(ctx.db, {r.user_id for r in rows if r.user_id})
    set_tenant(ctx.db, ctx.org_id)
    return [audit_out(r, names) for r in rows]


def audit_out(r: AuditLog, names: dict) -> dict:
    return {"id": str(r.id), "action": r.action, "entity_type": r.entity_type, "entity_id": r.entity_id,
            "vehicle_id": str(r.vehicle_id) if r.vehicle_id else None, "details": r.details,
            "user": names.get(r.user_id), "created_at": iso(r.created_at)}


def _user_names(db: Session, ids: set) -> dict:
    if not ids:
        return {}
    set_tenant(db, None, bypass=True)
    return {u.id: u.full_name or u.email for u in db.scalars(select(User).where(User.id.in_(ids))).all()}


# ------------------------------------------------------------------------------------------- GDPR
EXPORT_TABLES = [("vehicles", Vehicle), ("documents", VehicleDocument), ("extracted_fields", ExtractedField),
                 ("analyses", AIAnalysis), ("findings", ComplianceFinding), ("advertisements", Advertisement),
                 ("contracts", Contract), ("audit_logs", AuditLog), ("usage_records", UsageRecord),
                 ("notifications", Notification)]


def _json_value(v):
    if hasattr(v, "isoformat"):
        return v.isoformat()
    if v is not None and not isinstance(v, (int, float, bool, str, list, dict)):
        return str(v)
    return v


def _write_table(z: zipfile.ZipFile, db: Session, name: str, model, org_id) -> None:
    """Stream one table into the ZIP as a JSON array, 500 rows at a time (no ORM identity map growth)."""
    table = model.__table__
    cols = [c for c in table.columns if not (model is VehicleDocument and c.key == "extracted_text")]
    q = select(*cols).where(table.c.organisation_id == org_id).execution_options(yield_per=500)
    with z.open(f"{name}.json", "w", force_zip64=True) as f:
        f.write(b"[")
        first = True
        for row in db.execute(q):
            f.write((b"" if first else b",") + b"\n  " + json.dumps(
                {c.key: _json_value(v) for c, v in zip(cols, row)}, default=str).encode())
            first = False
        f.write(b"\n]\n")


def build_export(db: Session, org: Organisation, member_list: list, out) -> int:
    """Write the complete GDPR export (JSON data + all stored files) as a ZIP into the file object `out`.
    Memory use stays flat: rows are streamed in batches and files are copied in 1 MB chunks (AUD-26).
    Returns the number of files."""
    storage = get_storage()
    n_files = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
        z.writestr("organisation.json", json.dumps(org_out(org), indent=2, default=str))
        for name, model in EXPORT_TABLES:
            _write_table(z, db, name, model, org.id)
        z.writestr("members.json", json.dumps(member_list, indent=2, default=str))
        q = (select(VehicleDocument.id, VehicleDocument.vehicle_id, VehicleDocument.original_filename,
                    VehicleDocument.storage_key)
             .where(VehicleDocument.organisation_id == org.id).execution_options(yield_per=500))
        for doc_id, vehicle_id, filename, key in db.execute(q):
            try:
                with z.open(f"files/{vehicle_id}/{doc_id}_{filename}", "w", force_zip64=True) as f:
                    storage.copy_to(key, f)
                n_files += 1
            except Exception:
                z.writestr(f"files/{vehicle_id}/{doc_id}_MISSING.txt", "file missing from storage")
    return n_files


@router.get("/export")
def export_data(request: Request, ctx: OrgContext = Depends(require_role("owner"))):
    """GDPR data export: all organisation data as JSON plus every stored file, in one ZIP.

    The ZIP is built in a temporary file (EXPORT_TMP_DIR) and streamed from disk, then deleted, so large
    exports do not have to fit in memory."""
    import os
    import tempfile
    from fastapi.responses import FileResponse
    from starlette.background import BackgroundTask
    from ..ratelimit import limit
    limit(request, "gdpr_export", 5, 3600)
    tmp = tempfile.NamedTemporaryFile(prefix="autocheck-export-", suffix=".zip", delete=False,
                                      dir=get_settings().export_tmp_dir or None)
    try:
        with tmp:
            n_files = build_export(ctx.db, ctx.org, members(ctx), tmp)
        audit(ctx.db, ctx.org_id, ctx.user.id, "gdpr.export", "organisation", ctx.org_id, details={"files": n_files})
        ctx.db.commit()
    except Exception:
        os.unlink(tmp.name)
        raise
    fname = f"autocheck-export-{datetime.now().strftime('%Y%m%d')}.zip"
    return FileResponse(tmp.name, media_type="application/zip", filename=fname,
                        background=BackgroundTask(os.unlink, tmp.name))


def purge_organisation(db: Session, org: Organisation) -> int:
    """Delete all files and all rows of an organisation (cascade). Returns number of deleted files."""
    storage = get_storage()
    keys = [d.storage_key for d in db.scalars(select(VehicleDocument).where(VehicleDocument.organisation_id == org.id)).all()]
    for k in keys:
        storage.delete(k)
    set_tenant(db, None, bypass=True)
    db.execute(delete(AuditLog).where(AuditLog.organisation_id == org.id))
    db.delete(org)
    db.add(AuditLog(organisation_id=None, action="gdpr.organisation_deleted", entity_type="organisation",
                    entity_id=str(org.id), details={"files_deleted": len(keys)}))
    db.commit()
    return len(keys)


@router.post("/delete")
def delete_org(body: DeleteOrgIn, ctx: OrgContext = Depends(require_role("owner"))):
    """GDPR erasure of the complete organisation workspace (irreversible)."""
    if body.confirm_name.strip() != ctx.org.name or not verify_password(body.password, ctx.user.password_hash):
        raise HTTPException(400, "confirmation_failed")
    if ctx.org.stripe_customer_id:
        sub = ctx.db.scalars(select(Subscription).where(Subscription.organisation_id == ctx.org_id)).first()
        if sub and sub.status in ("active", "past_due") and not sub.cancel_at_period_end:
            raise HTTPException(409, "cancel_subscription_first")
    n = purge_organisation(ctx.db, ctx.org)
    return {"ok": True, "files_deleted": n}


@router.post("/account/delete")
def delete_my_account(request: Request, body: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """GDPR erasure of the user's own account. Sole owners must delete or transfer their organisation first."""
    if not verify_password(str(body.get("password", "")), user.password_hash):
        raise HTTPException(400, "confirmation_failed")
    set_tenant(db, None, bypass=True)
    for m in db.scalars(select(OrganisationMember).where(OrganisationMember.user_id == user.id)).all():
        if m.role == "owner":
            owners = db.scalar(select(func.count()).where(OrganisationMember.organisation_id == m.organisation_id,
                                                          OrganisationMember.role == "owner"))
            if owners <= 1:
                raise HTTPException(409, "sole_owner_transfer_or_delete_org_first")
    db.add(AuditLog(organisation_id=None, user_id=None, action="gdpr.user_deleted", entity_type="user", entity_id=str(user.id)))
    db.delete(user)
    db.commit()
    return {"ok": True}
