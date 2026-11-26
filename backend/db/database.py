"""SQLAlchemy SQLite engine, session factory, and WAL configuration."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_STORAGE_DIR = Path(os.getenv("FORGEAI_STORAGE_DIR", str(BASE_DIR / "storage")))
DEFAULT_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_DB_PATH = DEFAULT_STORAGE_DIR / "forgeai.db"


def get_database_url() -> str:
    return os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH}")


class Base(DeclarativeBase):
    """Declarative base for ForgeAI SQLAlchemy models."""


_ENGINE_CACHE: dict[str, any] = {}


def get_engine(database_url: str | None = None):
    url = database_url or get_database_url()
    if url not in _ENGINE_CACHE:
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        eng = create_engine(url, connect_args=connect_args, future=True)
        if url.startswith("sqlite"):
            @event.listens_for(eng, "connect")
            def _set_sqlite_pragmas(dbapi_connection, _connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA journal_mode=WAL;")
                cursor.execute("PRAGMA foreign_keys=ON;")
                cursor.close()
        _ENGINE_CACHE[url] = eng
    return _ENGINE_CACHE[url]


def get_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    eng = get_engine(database_url)
    return sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(database_url: str | None = None) -> None:
    import backend.db.models  # noqa: F401

    eng = get_engine(database_url)
    Base.metadata.create_all(bind=eng)


def get_db() -> Generator[Session, None, None]:
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
