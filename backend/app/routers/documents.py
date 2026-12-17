import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel
from sqlalchemy import func, or_, select

from ..config import get_settings
from ..deps import OrgContext, enforce_ai_quota, get_org_context, require_feature, require_role, require_writable
from ..models import AIAnalysis, Vehicle, VehicleDocument
from ..serializers import document_out, iso
from ..services.events import audit, usage
from ..services.files import FileRejected, validate_upload
from ..services.pipeline import dispatch, enqueue_document, enqueue_vehicle_analysis, org_priority
from ..services.rule_extractor import DOC_TYPES
from ..services.storage import get_storage
from .vehicles import get_vehicle, lang_of

router = APIRouter(prefix="/api", tags=["documents"])


def get_document(ctx: OrgContext, doc_id) -> VehicleDocument:
    try:
        did = uuid.UUID(str(doc_id))
    except ValueError:
        raise HTTPException(404, "not_found")
    d = ctx.db.scalars(select(VehicleDocument).where(VehicleDocument.id == did,
                                                     VehicleDocument.organisation_id == ctx.org_id)).first()
    if not d:
        raise HTTPException(404, "not_found")
    return d


@router.post("/vehicles/{vehicle_id}/documents", status_code=201)
async def upload(vehicle_id: str, file: UploadFile = File(...), kind: str = Form("document"),
                 replaces: str | None = Form(None), ctx: OrgContext = Depends(require_feature("document_scanning"))):
    if kind not in ("document", "photo"):
        raise HTTPException(422, "invalid_kind")
    v = get_vehicle(ctx, vehicle_id)
    if kind == "document":
        enforce_ai_quota(ctx)
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    try:
        vf = validate_upload(data, file.filename or "upload", allow_images=True)
    except FileRejected as e:
        raise HTTPException(422, e.code)
    if kind == "photo" and vf.ext == "pdf":
        raise HTTPException(422, "photo_must_be_image")
    previous = None
    if replaces:
        previous = get_document(ctx, replaces)
        if previous.vehicle_id != v.id or previous.deleted_at:
            raise HTTPException(422, "invalid_replaces")
    duplicate = ctx.db.scalars(select(VehicleDocument).where(VehicleDocument.vehicle_id == v.id, VehicleDocument.sha256 == vf.sha256,
                                                             VehicleDocument.deleted_at.is_(None))).first()
    doc_id = uuid.uuid4()
    key = f"org/{ctx.org_id}/vehicles/{v.id}/{doc_id}.{vf.ext}"
    get_storage().put(key, vf.data, vf.mime_type)
    doc = VehicleDocument(id=doc_id, organisation_id=ctx.org_id, vehicle_id=v.id, kind=kind, original_filename=vf.safe_name,
                          storage_key=key, mime_type=vf.mime_type, size_bytes=len(vf.data), sha256=vf.sha256,
                          page_count=vf.page_count, uploaded_by=ctx.user.id,
                          processing_status="pending" if kind == "document" else "skipped")
    if previous:
        doc.supersedes_id, doc.version = previous.id, previous.version + 1
        previous.deleted_at = datetime.now(timezone.utc)
    ctx.db.add(doc)
    ctx.db.flush()
    jobs = []
    if kind == "document":
        jobs.append(enqueue_document(ctx.db, doc, ctx.user.id, org_priority(ctx.db, ctx.org_id)))
    usage(ctx.db, ctx.org_id, "document_upload", meta={"bytes": len(vf.data)})
    audit(ctx.db, ctx.org_id, ctx.user.id, "document.uploaded", "document", doc.id, v.id,
          {"filename": vf.safe_name, "kind": kind, "version": doc.version, "replaces": replaces})
    ctx.db.commit()
    dispatch([j.id for j in jobs])
    ctx.db.refresh(doc)
    out = document_out(doc, lang_of(ctx, None))
    out["duplicate_of"] = str(duplicate.id) if duplicate else None
    return out


@router.get("/vehicles/{vehicle_id}/documents")
def vehicle_documents(vehicle_id: str, include_deleted: bool = False, lang: str | None = None,
                      ctx: OrgContext = Depends(get_org_context)):
    v = get_vehicle(ctx, vehicle_id)
    q = select(VehicleDocument).where(VehicleDocument.vehicle_id == v.id)
    if not include_deleted:
        q = q.where(VehicleDocument.deleted_at.is_(None))
    L = lang_of(ctx, lang)
    return [document_out(d, L) for d in ctx.db.scalars(q.order_by(VehicleDocument.created_at.desc())).all()]


@router.get("/documents")
def list_documents(q: str | None = None, doc_type: str | None = None, status: str | None = None, vehicle_id: str | None = None,
                   limit: int = Query(50, le=200), offset: int = 0, lang: str | None = None,
                   ctx: OrgContext = Depends(get_org_context)):
    query = (select(VehicleDocument, Vehicle).join(Vehicle, Vehicle.id == VehicleDocument.vehicle_id)
             .where(VehicleDocument.organisation_id == ctx.org_id, VehicleDocument.deleted_at.is_(None),
                    VehicleDocument.kind == "document", Vehicle.deleted_at.is_(None)))
    if q:
        like = f"%{q}%"
        query = query.where(or_(VehicleDocument.original_filename.ilike(like), Vehicle.reference.ilike(like),
                                Vehicle.brand.ilike(like), Vehicle.model.ilike(like), Vehicle.vin.ilike(like)))
    if doc_type:
        query = query.where(VehicleDocument.doc_type == doc_type)
    if status:
        query = query.where(VehicleDocument.processing_status == status)
    if vehicle_id:
        query = query.where(VehicleDocument.vehicle_id == vehicle_id)
    total = ctx.db.scalar(select(func.count()).select_from(query.subquery()))
    L = lang_of(ctx, lang)
    rows = ctx.db.execute(query.order_by(VehicleDocument.created_at.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": [{**document_out(d, L), "vehicle": {"id": str(v.id), "reference": v.reference,
                                                                          "label": " ".join(x for x in [v.brand, v.model] if x)}}
                                      for d, v in rows]}


@router.get("/documents/{doc_id}")
def get_doc(doc_id: str, lang: str | None = None, ctx: OrgContext = Depends(get_org_context)):
    d = get_document(ctx, doc_id)
    out = document_out(d, lang_of(ctx, lang))
    out["extracted_text_preview"] = (d.extracted_text or "")[:5000]
    return out


@router.get("/documents/{doc_id}/versions")
def versions(doc_id: str, lang: str | None = None, ctx: OrgContext = Depends(get_org_context)):
    d = get_document(ctx, doc_id)
    chain = [d]
    while chain[-1].supersedes_id:
        prev = ctx.db.get(VehicleDocument, chain[-1].supersedes_id)
        if not prev:
            break
        chain.append(prev)
    newer = d
    while True:
        nxt = ctx.db.scalars(select(VehicleDocument).where(VehicleDocument.supersedes_id == newer.id)).first()
        if not nxt:
            break
        chain.insert(0, nxt)
        newer = nxt
    L = lang_of(ctx, lang)
    return [document_out(x, L) for x in chain]


@router.get("/documents/{doc_id}/file")
def download(doc_id: str, disposition: str = "inline", ctx: OrgContext = Depends(get_org_context)):
    d = get_document(ctx, doc_id)
    storage = get_storage()
    audit(ctx.db, ctx.org_id, ctx.user.id, "document.downloaded", "document", d.id, d.vehicle_id)
    ctx.db.commit()
    url = storage.signed_url(d.storage_key, 60)
    if url:
        return RedirectResponse(url, status_code=302)
    disp = "attachment" if disposition == "attachment" else "inline"
    return Response(storage.get(d.storage_key), media_type=d.mime_type, headers={
        "Content-Disposition": f'{disp}; filename="{d.original_filename}"', "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self'; style-src 'unsafe-inline'",
        "Cache-Control": "private, no-store"})


class DocPatch(BaseModel):
    doc_type: str


@router.patch("/documents/{doc_id}")
def set_doc_type(doc_id: str, body: DocPatch, lang: str | None = None, ctx: OrgContext = Depends(require_writable)):
    if body.doc_type not in DOC_TYPES:
        raise HTTPException(422, "invalid_doc_type")
    d = get_document(ctx, doc_id)
    audit(ctx.db, ctx.org_id, ctx.user.id, "document.type_changed", "document", d.id, d.vehicle_id,
          {"from": d.doc_type, "to": body.doc_type})
    d.doc_type, d.doc_type_source, d.doc_type_confidence = body.doc_type, "user", 1
    a = enqueue_vehicle_analysis(ctx.db, ctx.org_id, d.vehicle_id, ctx.user.id)
    ctx.db.commit()
    dispatch([a.id])
    return document_out(d, lang_of(ctx, lang))


@router.post("/documents/{doc_id}/reprocess", status_code=202)
def reprocess(doc_id: str, ctx: OrgContext = Depends(require_feature("ai_extraction"))):
    d = get_document(ctx, doc_id)
    if d.kind != "document" or d.deleted_at:
        raise HTTPException(422, "not_processable")
    enforce_ai_quota(ctx)
    a = enqueue_document(ctx.db, d, ctx.user.id, org_priority(ctx.db, ctx.org_id))
    audit(ctx.db, ctx.org_id, ctx.user.id, "document.reprocess", "document", d.id, d.vehicle_id)
    ctx.db.commit()
    dispatch([a.id])
    return {"analysis_id": str(a.id)}


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, ctx: OrgContext = Depends(get_org_context)):
    d = get_document(ctx, doc_id)
    if d.kind == "document" and not ctx.has_role("admin"):
        # Vehicle documents are evidence: only owners/admins may delete them (AUD-31). Photos: any member.
        raise HTTPException(403, "insufficient_role")
    get_storage().delete(d.storage_key)
    audit(ctx.db, ctx.org_id, ctx.user.id, "document.deleted", "document", d.id, d.vehicle_id, {"filename": d.original_filename})
    vid, kind = d.vehicle_id, d.kind
    ctx.db.delete(d)
    jobs = []
    if kind == "document":
        jobs.append(enqueue_vehicle_analysis(ctx.db, ctx.org_id, vid, ctx.user.id))
    ctx.db.commit()
    dispatch([j.id for j in jobs])
    return {"ok": True}


@router.get("/analyses")
def list_analyses(vehicle_id: str | None = None, status: str | None = None, limit: int = Query(50, le=200),
                  ctx: OrgContext = Depends(get_org_context)):
    q = (select(AIAnalysis, Vehicle, VehicleDocument).outerjoin(Vehicle, Vehicle.id == AIAnalysis.vehicle_id)
         .outerjoin(VehicleDocument, VehicleDocument.id == AIAnalysis.document_id)
         .where(AIAnalysis.organisation_id == ctx.org_id))
    if vehicle_id:
        q = q.where(AIAnalysis.vehicle_id == vehicle_id)
    if status:
        q = q.where(AIAnalysis.status == status)
    rows = ctx.db.execute(q.order_by(AIAnalysis.created_at.desc()).limit(limit)).all()
    return [{"id": str(a.id), "kind": a.kind, "status": a.status, "engine": a.engine, "result": a.result,
             "error": "processing_failed" if a.error else None, "created_at": iso(a.created_at), "finished_at": iso(a.finished_at),
             "vehicle": {"id": str(v.id), "reference": v.reference, "label": " ".join(x for x in [v.brand, v.model] if x)} if v else None,
             "document": {"id": str(d.id), "name": d.original_filename} if d else None} for a, v, d in rows]
