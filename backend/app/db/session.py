from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

_db_url = settings.database_url
if _db_url == "sqlite:///./learning_monitor.db":
    _sqlite_path = Path(__file__).resolve().parents[2] / "learning_monitor.db"
    _db_url = f"sqlite:///{_sqlite_path.as_posix()}"

connect_args = {"check_same_thread": False} if _db_url.startswith("sqlite") else {}
engine = create_engine(_db_url, pool_pre_ping=True, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db():
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
