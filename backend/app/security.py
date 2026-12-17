import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from .config import get_settings

ALGO = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:
        return False


def validate_password_strength(password: str) -> str | None:
    if len(password) < 10:
        return "password_too_short"
    if password.lower() == password or password.upper() == password or not any(c.isdigit() for c in password):
        return "password_too_weak"
    return None


def create_access_token(user_id: uuid.UUID, token_version: int, org_id: uuid.UUID | None = None,
                        session_id: uuid.UUID | None = None, expires_at: datetime | None = None) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "tv": token_version, "iat": now,
               "exp": expires_at or now + timedelta(minutes=s.jwt_ttl_minutes), "iss": "autocheck-ai"}
    if session_id:
        payload["sid"] = str(session_id)
    if org_id:
        payload["org"] = str(org_id)
    return jwt.encode(payload, s.jwt_secret, algorithm=ALGO)


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, get_settings().jwt_secret, algorithms=[ALGO], issuer="autocheck-ai")


def new_opaque_token() -> tuple[str, str]:
    """Returns (token for the user, sha256 hash to store)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()
