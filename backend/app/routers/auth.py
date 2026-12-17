import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db, set_tenant
from ..deps import get_current_user, get_subscription, subscription_is_usable
from ..models import AuthToken, Invitation, Organisation, OrganisationMember, User
from .. import ratelimit
from ..ratelimit import client_ip, limit
from ..security import (create_access_token, hash_password, hash_token, new_opaque_token, validate_password_strength,
                        verify_password)
from ..services import email as mailer
from ..services.billing import start_trial
from ..services.events import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)
    full_name: str = Field(min_length=1, max_length=200)
    organisation_name: str = Field(min_length=2, max_length=200)
    language: str = Field(default="nl", pattern="^(nl|fr|en)$")


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)
    organisation_id: uuid.UUID | None = None


class TokenIn(BaseModel):
    token: str = Field(max_length=200)


class EmailIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(max_length=200)


class AcceptInviteIn(BaseModel):
    token: str = Field(max_length=200)
    full_name: str | None = Field(default=None, max_length=200)
    password: str | None = Field(default=None, max_length=200)


class MeUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=200)
    language: str | None = Field(default=None, pattern="^(nl|fr|en)$")


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str


_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


def _check_password(pw: str):
    if err := validate_password_strength(pw):
        raise HTTPException(422, err)


def _issue_token(db: Session, user: User, purpose: str, hours: int) -> str:
    raw, hashed = new_opaque_token()
    db.add(AuthToken(user_id=user.id, purpose=purpose, token_hash=hashed,
                     expires_at=datetime.now(timezone.utc) + timedelta(hours=hours)))
    return raw


def _consume_token(db: Session, raw: str, purpose: str) -> User:
    tok = db.scalars(select(AuthToken).where(AuthToken.token_hash == hash_token(raw), AuthToken.purpose == purpose)).first()
    if not tok or tok.used_at or tok.expires_at < datetime.now(timezone.utc):
        raise HTTPException(400, "invalid_or_expired_token")
    tok.used_at = datetime.now(timezone.utc)
    return db.get(User, tok.user_id)


def _set_cookie(response: Response, token: str):
    s = get_settings()
    response.set_cookie(s.session_cookie_name, token, httponly=True, secure=s.cookie_secure, samesite="lax",
                        max_age=s.jwt_ttl_minutes * 60, path="/")


def _is_admin_email(email: str) -> bool:
    return email.lower() in [e.strip().lower() for e in get_settings().platform_admin_emails.split(",") if e.strip()]


def _sync_admin(user: User) -> None:
    """Platform-admin bootstrap by e-mail, but only once the inbox is proven. Note: removing an address from
    PLATFORM_ADMIN_EMAILS does NOT revoke an existing grant; revoke it explicitly in the database."""
    if _is_admin_email(user.email):
        user.is_platform_admin = bool(user.email_verified_at)


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    limit(request, "register", 10, 3600)
    _check_password(body.password)
    set_tenant(db, None, bypass=True)
    email = body.email.lower()
    if db.scalar(select(func.count(User.id)).where(User.email == email)):
        raise HTTPException(409, "email_already_registered")
    user = User(email=email, password_hash=hash_password(body.password), full_name=body.full_name.strip(),
                language=body.language, is_platform_admin=False)  # granted only after e-mail verification (see _sync_admin)
    org = Organisation(name=body.organisation_name.strip(), default_language=body.language, email=email)
    db.add_all([user, org])
    db.flush()
    db.add(OrganisationMember(organisation_id=org.id, user_id=user.id, role="owner"))
    start_trial(db, org)
    raw = _issue_token(db, user, "verify_email", 48)
    audit(db, org.id, user.id, "auth.registered", "user", user.id)
    db.commit()
    mailer.send(email, "verify_email", body.language, link=f"{get_settings().frontend_url}/verify-email?token={raw}")
    return {"ok": True, "email_verification_required": get_settings().require_email_verification}


@router.post("/verify-email")
def verify_email(body: TokenIn, db: Session = Depends(get_db)):
    set_tenant(db, None, bypass=True)
    user = _consume_token(db, body.token, "verify_email")
    user.email_verified_at = user.email_verified_at or datetime.now(timezone.utc)
    _sync_admin(user)
    db.commit()
    return {"ok": True}


@router.post("/resend-verification")
def resend_verification(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limit(request, "resend", 5, 3600)
    if user.email_verified_at:
        return {"ok": True}
    set_tenant(db, None, bypass=True)
    raw = _issue_token(db, user, "verify_email", 48)
    db.commit()
    mailer.send(user.email, "verify_email", user.language, link=f"{get_settings().frontend_url}/verify-email?token={raw}")
    return {"ok": True}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    limit(request, "login", 20, 900)
    email = body.email.lower()
    ratelimit.check_key("login_fail", email, 10, 900)  # per-account lockout against distributed guessing
    set_tenant(db, None, bypass=True)
    user = db.scalars(select(User).where(User.email == email)).first()
    # always run bcrypt, so response time does not reveal whether the account exists
    password_ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not user.is_active or not password_ok:
        ratelimit.register_key("login_fail", email, 10, 900)
        raise HTTPException(401, "invalid_credentials")
    member = None
    if body.organisation_id:
        member = db.scalars(select(OrganisationMember).where(OrganisationMember.user_id == user.id,
                                                             OrganisationMember.organisation_id == body.organisation_id)).first()
    user.last_login_at = datetime.now(timezone.utc)
    _sync_admin(user)
    db.commit()
    token = create_access_token(user.id, user.token_version, member.organisation_id if member else None)
    _set_cookie(response, token)
    return {"access_token": token, "token_type": "bearer", "email_verified": bool(user.email_verified_at)}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(get_settings().session_cookie_name, path="/")
    return {"ok": True}


@router.post("/logout-all")
def logout_all(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    set_tenant(db, None, bypass=True)
    user.token_version += 1
    db.commit()
    response.delete_cookie(get_settings().session_cookie_name, path="/")
    return {"ok": True}


@router.post("/forgot-password")
def forgot_password(body: EmailIn, request: Request, db: Session = Depends(get_db)):
    limit(request, "forgot", 5, 900)
    set_tenant(db, None, bypass=True)
    user = db.scalars(select(User).where(User.email == body.email.lower())).first()
    if user and user.is_active:
        raw = _issue_token(db, user, "reset_password", 1)
        db.commit()
        mailer.send(user.email, "reset_password", user.language, link=f"{get_settings().frontend_url}/reset-password?token={raw}")
    return {"ok": True}  # same answer whether or not the account exists


@router.post("/reset-password")
def reset_password(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    limit(request, "reset", 10, 900)
    _check_password(body.password)
    set_tenant(db, None, bypass=True)
    user = _consume_token(db, body.token, "reset_password")
    user.password_hash = hash_password(body.password)
    user.token_version += 1  # revoke existing sessions
    user.email_verified_at = user.email_verified_at or datetime.now(timezone.utc)  # inbox ownership proven
    audit(db, None, user.id, "auth.password_reset", "user", user.id)
    db.commit()
    return {"ok": True}


@router.post("/change-password")
def change_password(body: ChangePasswordIn, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "invalid_current_password")
    _check_password(body.new_password)
    set_tenant(db, None, bypass=True)
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    db.commit()
    token = create_access_token(user.id, user.token_version)
    _set_cookie(response, token)
    return {"ok": True, "access_token": token}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    set_tenant(db, None, bypass=True)
    members = db.scalars(select(OrganisationMember).where(OrganisationMember.user_id == user.id)
                         .order_by(OrganisationMember.created_at)).all()
    orgs = []
    for m in members:
        org = db.get(Organisation, m.organisation_id)
        sub = get_subscription(db, org.id)
        orgs.append({"id": str(org.id), "name": org.name, "role": m.role, "default_language": org.default_language,
                     "subscription": {"status": sub.status, "plan_code": sub.plan.code, "plan_name": sub.plan.name,
                                      "features": sub.plan.features, "usable": subscription_is_usable(sub),
                                      "trial_ends_at": sub.trial_ends_at.isoformat() if sub.trial_ends_at else None} if sub else None})
    return {"id": str(user.id), "email": user.email, "full_name": user.full_name, "language": user.language,
            "email_verified": bool(user.email_verified_at), "is_platform_admin": user.is_platform_admin,
            "organisations": orgs}


@router.patch("/me")
def update_me(body: MeUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    set_tenant(db, None, bypass=True)
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    if body.language:
        user.language = body.language
    db.commit()
    return {"ok": True}


@router.get("/invitations/{token}")
def invitation_info(token: str, db: Session = Depends(get_db)):
    set_tenant(db, None, bypass=True)
    inv = db.scalars(select(Invitation).where(Invitation.token_hash == hash_token(token))).first()
    if not inv or inv.accepted_at or inv.expires_at < datetime.now(timezone.utc):
        raise HTTPException(404, "invitation_invalid")
    org = db.get(Organisation, inv.organisation_id)
    exists = bool(db.scalar(select(func.count(User.id)).where(User.email == inv.email)))
    return {"organisation_name": org.name, "email": inv.email, "role": inv.role, "account_exists": exists}


@router.post("/invitations/accept")
def accept_invitation(body: AcceptInviteIn, request: Request, response: Response, db: Session = Depends(get_db)):
    limit(request, "invite", 20, 3600)
    set_tenant(db, None, bypass=True)
    inv = db.scalars(select(Invitation).where(Invitation.token_hash == hash_token(body.token))).first()
    if not inv or inv.accepted_at or inv.expires_at < datetime.now(timezone.utc):
        raise HTTPException(400, "invitation_invalid")
    user = db.scalars(select(User).where(User.email == inv.email)).first()
    if user:
        if not body.password or not verify_password(body.password, user.password_hash):
            raise HTTPException(401, "invalid_credentials")
    else:
        if not body.password or not body.full_name:
            raise HTTPException(422, "name_and_password_required")
        _check_password(body.password)
        user = User(email=inv.email, password_hash=hash_password(body.password), full_name=body.full_name.strip(),
                    email_verified_at=datetime.now(timezone.utc))  # invitation link proves inbox ownership
        db.add(user)
        db.flush()
    exists = db.scalars(select(OrganisationMember).where(OrganisationMember.organisation_id == inv.organisation_id,
                                                         OrganisationMember.user_id == user.id)).first()
    if not exists:
        db.add(OrganisationMember(organisation_id=inv.organisation_id, user_id=user.id, role=inv.role))
    inv.accepted_at = datetime.now(timezone.utc)
    audit(db, inv.organisation_id, user.id, "member.joined", "user", user.id, details={"role": inv.role})
    db.commit()
    token = create_access_token(user.id, user.token_version, inv.organisation_id)
    _set_cookie(response, token)
    return {"ok": True, "access_token": token, "organisation_id": str(inv.organisation_id)}
