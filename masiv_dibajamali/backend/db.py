from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlmodel import SQLModel, Session, create_engine

# One SQLite file next to the backend code
DATABASE_URL = "sqlite:///app.db"

# echo=False keeps logs quiet; set to True if you want SQL printed
engine = create_engine(DATABASE_URL, echo=False, future=True)


def init_db() -> None:
    """Create DB tables if they don't exist."""
    from models import Project, User  # noqa: F401  (import registers models)
    SQLModel.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    """FastAPI dependency that yields a DB session."""
    with Session(engine) as session:
        yield session


@contextmanager
def session_scope() -> Iterator[Session]:
    """Plain context manager if you need sessions outside FastAPI deps."""
    with Session(engine) as session:
        yield session
