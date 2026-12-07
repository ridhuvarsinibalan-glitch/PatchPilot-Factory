"""SQLite / SQLAlchemy engine, connection lifecycle, and session management."""

from pathlib import Path
from typing import Generator
from sqlalchemy import Engine, create_engine, event, text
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


def _apply_safe_sqlite_migrations(bind_engine: Engine) -> None:
    """Apply backward-compatible additive SQLite column migrations for existing DB files."""
    if not str(bind_engine.url).startswith("sqlite"):
        return

    expected_columns = {
        "workflows": {
            "require_approval": "BOOLEAN NOT NULL DEFAULT 0",
        },
        "approvals": {
            "requested_by": "VARCHAR(64) NOT NULL DEFAULT 'ORCHESTRATOR'",
            "reason": "TEXT",
            "expires_at": "DATETIME",
        },
    }
    with bind_engine.begin() as conn:
        for table_name, cols in expected_columns.items():
            existing = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            }
            for col_name, col_def in cols.items():
                if col_name not in existing:
                    conn.execute(
                        text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")
                    )


def init_db(target_engine: Engine | None = None) -> None:
    """Create all registered database tables if they do not exist and apply additive migrations."""
    import app.database.models  # noqa: F401 - register ORM models before metadata creation

    bind_engine = target_engine or engine
    Base.metadata.create_all(bind=bind_engine)
    _apply_safe_sqlite_migrations(bind_engine)
