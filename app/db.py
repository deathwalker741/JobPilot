"""Database engine, initialization, and session management."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Generator

from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

from app.config import settings
import app.models  # noqa: F401 - ensure all models are registered on SQLModel.metadata


def get_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine configured for SQLite."""
    url = database_url or settings.database_url
    if url.startswith("sqlite:///") and url != "sqlite:///:memory:":
        settings.ensure_dirs()
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, echo=False, connect_args=connect_args)


engine = get_engine()


def init_db(target_engine: Engine | None = None) -> None:
    """Create all SQLModel tables if they do not exist."""
    active_engine = target_engine or engine
    SQLModel.metadata.create_all(active_engine)


@contextmanager
def get_session(target_engine: Engine | None = None) -> Generator[Session, None, None]:
    """Context manager yielding a SQLModel Session."""
    active_engine = target_engine or engine
    with Session(active_engine) as session:
        yield session


def get_db_session() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a SQLModel Session."""
    with Session(engine) as session:
        yield session

