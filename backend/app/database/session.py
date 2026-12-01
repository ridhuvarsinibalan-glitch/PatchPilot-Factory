"""SQLite / SQLAlchemy engine, connection lifecycle, and session management."""

from pathlib import Path
from typing import Generator
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from app.core.config import settings


def _configure_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    """Enforce SQLite foreign key constraints and WAL journaling on every connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy Engine, ensuring parent directories exist for SQLite."""
    url = database_url or settings.database_url
    is_sqlite = url.startswith("sqlite")

    if url.startswith("sqlite:///") and url != "sqlite:///:memory:":
        raw_path = url.replace("sqlite:///", "", 1)
        sqlite_path = Path(raw_path)
        sqlite_path.parent.mkdir(parents=True, exist_ok=True)

    connect_args = {"check_same_thread": False} if is_sqlite else {}
    db_engine = create_engine(url, connect_args=connect_args, echo=False, future=True)

    if is_sqlite:
        event.listen(db_engine, "connect", _configure_sqlite_pragma)

    return db_engine


engine = create_db_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(target_engine: Engine | None = None) -> None:
    """Create all registered database tables if they do not exist."""
    import app.database.models  # noqa: F401 - register ORM models before metadata creation

    bind_engine = target_engine or engine
    Base.metadata.create_all(bind=bind_engine)
