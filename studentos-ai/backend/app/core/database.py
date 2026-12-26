from __future__ import annotations

from collections.abc import Generator
from typing import Optional

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Shared SQLAlchemy declarative base for all StudentOS AI models."""


_engine: Optional[Engine] = None
_SessionLocal: Optional[sessionmaker[Session]] = None


def _normalize_db_url(url: str) -> str:
    # Support standard postgres:// or postgresql:// URLs with psycopg v3
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://") and "+psycopg" not in url and "+asyncpg" not in url:
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def get_engine() -> Optional[Engine]:
    global _engine, _SessionLocal
    settings = get_settings()
    if not settings.database_url:
        return None
    if _engine is None:
        db_url = _normalize_db_url(settings.database_url)
        connect_args = {}
        engine_kwargs: dict = {"pool_pre_ping": True}
        if db_url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
        else:
            engine_kwargs["pool_size"] = 5
            engine_kwargs["max_overflow"] = 10
            engine_kwargs["pool_recycle"] = 1800
        _engine = create_engine(db_url, connect_args=connect_args, **engine_kwargs)
        if db_url.startswith("sqlite"):
            @event.listens_for(_engine, "connect")
            def _set_sqlite_pragma(dbapi_connection, _connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine)
    return _engine


def reset_engine() -> None:
    """Dispose and reset cached engine (used by tests when changing DATABASE_URL)."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


def get_session_factory() -> Optional[sessionmaker[Session]]:
    get_engine()
    return _SessionLocal


def is_postgres(db: Session) -> bool:
    return db.bind is not None and db.bind.dialect.name == "postgresql"


def set_request_rls_context(db: Session, user_id: str, role: str = "authenticated") -> None:
    """
    Safely set Supabase-compatible JWT claims inside the current PostgreSQL transaction.
    Uses SET LOCAL so pooled connections never leak identity across requests.
    """
    if not is_postgres(db):
        return
    claims = f'{{"sub": "{user_id}", "role": "{role}"}}'
    db.execute(text("SELECT set_config('request.jwt.claims', :claims, true)"), {"claims": claims})
    db.execute(text("SELECT set_config('request.jwt.claim.sub', :sub, true)"), {"sub": user_id})


def get_db() -> Generator[Session, None, None]:
    factory = get_session_factory()
    if factory is None:
        raise RuntimeError(
            "DATABASE_URL is not configured. Add your Supabase PostgreSQL connection string in backend/.env."
        )
    db = factory()
    try:
        yield db
    finally:
        db.close()


def check_database_health() -> dict:
    engine = get_engine()
    if engine is None:
        return {"connected": False, "dialect": None, "reason": "DATABASE_URL is not configured"}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            dialect = engine.dialect.name
            pgvector_ok = False
            if dialect == "postgresql":
                row = conn.execute(
                    text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
                ).scalar()
                pgvector_ok = bool(row)
            return {
                "connected": True,
                "dialect": dialect,
                "pgvector_enabled": pgvector_ok if dialect == "postgresql" else None,
            }
    except Exception as exc:
        return {"connected": False, "dialect": engine.dialect.name, "reason": str(exc)}
