"""Database session management."""
from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from .config import settings

connect_args: dict[str, object] = {}
if settings.is_sqlite:
    connect_args = {"check_same_thread": False}
    if settings.database_url.startswith("sqlite:///"):
        db_path = Path(settings.database_url.removeprefix("sqlite:///"))
        db_path.parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(settings.database_url, connect_args=connect_args, future=True)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record):  # type: ignore[no-untyped-def]
    if settings.is_sqlite:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, future=True)


_ANALYSIS_COLUMN_MIGRATIONS: dict[str, str] = {
    "estimated_budget_npr": "FLOAT",
    "implementation_duration_years": "INTEGER",
    "target_population": "INTEGER",
    "latitude": "FLOAT",
    "longitude": "FLOAT",
    "research_run_id": "VARCHAR(48)",
}


def _migrate_analysis_columns() -> None:
    """Add assessment metadata columns to databases created before ADAPT-X.

    ``create_all`` never alters existing tables, so an existing local workspace
    needs a small idempotent add-column pass. SQLite and PostgreSQL both accept
    the emitted statements.
    """
    inspector = inspect(engine)
    if "analyses" not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns("analyses")}
    with engine.begin() as connection:
        for name, sql_type in _ANALYSIS_COLUMN_MIGRATIONS.items():
            if name not in existing:
                connection.execute(
                    text(f"ALTER TABLE analyses ADD COLUMN {name} {sql_type}")
                )


def init_db() -> None:
    # Importing models registers every table on Base.metadata.
    from . import models  # noqa: F401
    from .models import Base

    Base.metadata.create_all(bind=engine)
    _migrate_analysis_columns()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
