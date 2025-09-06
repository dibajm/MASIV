from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import Column, JSON
from sqlmodel import Field, SQLModel


class Project(SQLModel, table=True):
    """
    Minimal 'Project' record that stores a name and an arbitrary JSON payload.
    JSON is stored using SQLAlchemy's JSON type (works fine on SQLite).
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    payload: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON)  # <- IMPORTANT: avoids "dict has no matching SQLAlchemy type"
    )
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


# Keeping a tiny User model in case you later need it
class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    email: Optional[str] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
