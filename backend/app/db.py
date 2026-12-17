"""Database engine/session.

Tenant isolation is enforced twice:
1. Every API query filters by organisation_id (application layer).
2. PostgreSQL Row Level Security (FORCE RLS) policies compare organisation_id with the
   transaction-local `app.current_org` setting (defence in depth). The setting is applied
   automatically at the start of every transaction from `session.info["tenant"]`.
"""
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


_engine = None
_SessionLocal = None


def get_engine():
    global _engine, _SessionLocal
    if _engine is None:
        s = get_settings()
        # Connections per process = pool_size + max_overflow. Keep (workers x instances x that) below the
        # database's max_connections, or put PgBouncer (transaction mode) in front.
        _engine = create_engine(s.database_url, pool_pre_ping=True, pool_size=s.db_pool_size,
                                max_overflow=s.db_max_overflow, pool_recycle=1800)
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
    return _engine


def reset_engine():
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


@event.listens_for(Session, "after_begin")
def _apply_tenant(session: Session, transaction, connection) -> None:
    org, bypass = session.info.get("tenant", ("", False))
    connection.execute(
        text("SELECT set_config('app.current_org', :o, true), set_config('app.bypass_rls', :b, true)"),
        {"o": org, "b": "on" if bypass else "off"},
    )


def new_session() -> Session:
    get_engine()
    return _SessionLocal()


def set_tenant(db: Session, org_id, bypass: bool = False) -> None:
    """Set the RLS context. Applies to the current transaction and all following ones."""
    db.info["tenant"] = (str(org_id) if org_id else "", bypass)
    if db.in_transaction():
        conn = db.connection()
        conn.execute(
            text("SELECT set_config('app.current_org', :o, true), set_config('app.bypass_rls', :b, true)"),
            {"o": db.info["tenant"][0], "b": "on" if bypass else "off"},
        )


def get_db() -> Iterator[Session]:
    db = new_session()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def system_session(org_id=None) -> Iterator[Session]:
    """Session for trusted backend code paths (worker, webhooks, auth lookups).
    Bypasses RLS only when no organisation is given."""
    db = new_session()
    try:
        set_tenant(db, org_id, bypass=org_id is None)
        yield db
    finally:
        db.close()
