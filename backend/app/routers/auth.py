import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db, set_tenant
from ..deps import get_current_user, get_subscription, subscription_summary
from ..models import AuthToken, Invitation, Organisation, OrganisationMember, User, UserSession
from .. import ratelimit
from ..ratelimit import client_ip, limit
from ..security import (create_access_token, decode_access_token, hash_password, hash_token, new_opaque_token, validate_password_strength,
                        verify_password)
from ..services import email as mailer
from ..services.billing import start_pilot, start_trial
from ..services.events import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)
    full_name: str = Field(min_length=1, max_length=200)
    organisation_name: str = Field(min_length=2, max_length=200)
    language: str = Field(default="nl", pattern="^(nl|fr|en)$")
    pilot_code: str | None = Field(default=None, max_length=80)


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


def _start_session(db: Session, user: User, org_id=None) -> str:
    """Create a server-side session row and return a JWT bound to it. Caller commits."""
    expires = datetime.now(timezone.utc) + timedelta(minutes=get_settings().jwt_ttl_minutes)
    sess = UserSession(user_id=user.id, expires_at=expires)
    db.add(sess)
    db.flush()
    return create_access_token(user.id, user.token_version, org_id, session_id=sess.id, expires_at=expires)


def _revoke_sessions(db: Session, user_id, except_id=None) -> None:
    q = update(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
    if except_id:
        q = q.where(UserSession.id != except_id)
    db.execute(q.values(revoked_at=datetime.now(timezone.utc)))


def _set_cookie(response: Response, token: str):
    s = get_settings()
    response.set_cookie(s.session_cookie_name, token, httponly=True, secure=s.cookie_secure, samesite="lax",
                        max_age=s.jwt_ttl_minutes * 60, path="/")


def _is_admin_email(email: str) -> bool:
    return email.lower() in [e.strip().lower() for e in get_settings().platform_admin_emails.split(",") if e.strip()]


def _sync_admin(user: User) -> None:
    """Platform admin = address listed in PLATFORM_ADMIN_EMAILS *and* verified. Removing an address from the
    list revokes the right (here at login, and immediately in require_platform_admin) (AUD-42)."""
    user.is_platform_admin = _is_admin_email(user.email) and bool(user.email_verified_at)


def pilot_codes() -> dict[str, str]:
    """PILOT_SIGNUP_CODES="CODE-1=Garage A Gent,CODE-2=Garage B Liège" -> {code: label}."""
    out = {}
    for part in get_settings().pilot_signup_codes.split(","):
        code, _, label = part.strip().partition("=")
        if code.strip():
            out[code.strip()] = (label.strip() or code.strip())[:80]
    return out


def _match_pilot_code(given: str | None) -> str | None:
    import hmac
    if not given:
        return None
    for code, label in pilot_codes().items():
        if hmac.compare_digest(code.encode(), given.strip().encode()):
            return label
    return None



def _verified(user) -> bool:
    """For the UI: no "confirm your e-mail" banner when the installation does not require it (local Docker setup
    without an e-mail server). Platform-admin rights still need a really confirmed address."""
    return bool(user.email_verified_at) or not get_settings().require_email_verification

@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    s = get_settings()
    limit(request, "register", 10, 3600)
    _check_password(body.password)
    pilot_label = None
    set_tenant(db, None, bypass=True)
    if s.pilot_mode:
        # Controlled pilot: only dealerships that received a sign-up code can create an organisation.
        # Employees join through invitations from their organisation's owner/admin.
        pilot_label = _match_pilot_code(body.pilot_code)
        if not pilot_label:
            raise HTTPException(403, "pilot_code_required")
        if db.scalar(select(func.count(Organisation.id)).where(Organisation.pilot_label == pilot_label)):
            raise HTTPException(403, "pilot_code_already_used")
    email = body.email.lower()
    password_hash = hash_password(body.password)  # always hashed: equal timing for new and existing addresses
    response = {"ok": True, "email_verification_required": s.require_email_verification}
    if db.scalar(select(func.count(User.id)).where(User.email == email)):
        # Same answer as a successful sign-up, so the endpoint does not reveal which addresses have an
        # account (AUD-25). The real owner of the address is told by e-mail.
        existing = db.scalars(select(User).where(User.email == email)).first()
        mailer.send(email, "account_exists", existing.language, link=f"{s.frontend_url}/login")
        return response
    user = User(email=email, password_hash=password_hash, full_name=body.full_name.strip(),
                language=body.language, is_platform_admin=False)  # granted only after e-mail verification (see _sync_admin)
    org = Organisation(name=body.organisation_name.strip(), default_language=body.language, email=email)
    if pilot_label:
        org.is_pilot, org.pilot_label = True, pilot_label
        org.pilot_ends_at = datetime.now(timezone.utc) + timedelta(days=s.pilot_duration_days)
    db.add_all([user, org])
    db.flush()
    db.add(OrganisationMember(organisation_id=org.id, user_id=user.id, role="owner"))
    if pilot_label:
        start_pilot(db, org)
    else:
        start_trial(db, org)
    raw = _issue_token(db, user, "verify_email", 48)
    audit(db, org.id, user.id, "auth.registered", "user", user.id, details={"pilot": pilot_label} if pilot_label else None)
    db.commit()
    mailer.send(email, "verify_email", body.language, link=f"{s.frontend_url}/verify-email?token={raw}")
    return response


@router.get("/signup-mode")
def signup_mode():
    """Tells the sign-up page whether a pilot code is needed."""
    return {"pilot_mode": get_settings().pilot_mode}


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
        if user and ratelimit.is_blocked("login_fail", email, 10, 900) \
                and not ratelimit.is_blocked("lock_notice", email, 1, 900):
            # AUD-30: the owner learns about the lockout and can lift it at once with a password reset.
            ratelimit.register_key("lock_notice", email, 1, 900)
            mailer.send(user.email, "account_locked", user.language, link=f"{get_settings().frontend_url}/forgot-password")
        raise HTTPException(401, "invalid_credentials")
    member = None
    if body.organisation_id:
        member = db.scalars(select(OrganisationMember).where(OrganisationMember.user_id == user.id,
                                                             OrganisationMember.organisation_id == body.organisation_id)).first()
    user.last_login_at = datetime.now(timezone.utc)
    _sync_admin(user)
    token = _start_session(db, user, member.organisation_id if member else None)
    db.commit()
    _set_cookie(response, token)
    return {"access_token": token, "token_type": "bearer", "email_verified": _verified(user)}


@router.post("/logout")
def logout(request: Request, response: Response, authorization: str | None = Header(default=None),
           db: Session = Depends(get_db)):
    """Ends THIS session server-side (the token is useless afterwards, also if it was copied) and clears the
    cookie. Always succeeds, also for an already expired/invalid token."""
    token = (authorization[7:] if authorization and authorization.lower().startswith("bearer ")
             else request.cookies.get(get_settings().session_cookie_name))
    if token:
        try:
            payload = decode_access_token(token)
            sid, uid = uuid.UUID(str(payload["sid"])), uuid.UUID(str(payload["sub"]))
        except (jwt.PyJWTError, KeyError, ValueError):
            sid = None
        if sid:
            set_tenant(db, None, bypass=True)
            sess = db.get(UserSession, sid)
            if sess and sess.user_id == uid and not sess.revoked_at:
                sess.revoked_at = datetime.now(timezone.utc)
                db.commit()
    response.delete_cookie(get_settings().session_cookie_name, path="/")
    return {"ok": True}


@router.post("/logout-all")
def logout_all(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    set_tenant(db, None, bypass=True)
    user.token_version += 1
    _revoke_sessions(db, user.id)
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
    _revoke_sessions(db, user.id)
    ratelimit.clear_key("login_fail", user.email, 900)  # proven inbox ownership lifts a lockout (AUD-30)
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
    _revoke_sessions(db, user.id)
    token = _start_session(db, user)
    db.commit()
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
                     "is_pilot": org.is_pilot,
                     "pilot_ends_at": org.pilot_ends_at.isoformat() if org.pilot_ends_at else None,
                     "subscription": subscription_summary(db, org.id, sub) if sub else None})
    return {"id": str(user.id), "email": user.email, "full_name": user.full_name, "language": user.language,
            "email_verified": _verified(user), "is_platform_admin": user.is_platform_admin,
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
        # Re-check the member limit on acceptance: the plan may have been downgraded since the invitation (AUD-29)
        sub = get_subscription(db, inv.organisation_id)
        members = db.scalar(select(func.count(OrganisationMember.id)).where(
            OrganisationMember.organisation_id == inv.organisation_id)) or 0
        if not sub or members >= sub.plan.max_members:
            db.rollback()
            raise HTTPException(402, "member_limit_reached")
        db.add(OrganisationMember(organisation_id=inv.organisation_id, user_id=user.id, role=inv.role))
    inv.accepted_at = datetime.now(timezone.utc)
    audit(db, inv.organisation_id, user.id, "member.joined", "user", user.id, details={"role": inv.role})
    token = _start_session(db, user, inv.organisation_id)
    db.commit()
    _set_cookie(response, token)
    return {"ok": True, "access_token": token, "organisation_id": str(inv.organisation_id)}
