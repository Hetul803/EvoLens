"""SQLite session configuration with a local-only default."""

from __future__ import annotations

import os
from collections.abc import Iterator

from sqlmodel import Session, SQLModel, create_engine

DATABASE_URL = os.getenv("EVOLENS_DATABASE_URL", "sqlite:///./evolens.db")
CONNECT_ARGS = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=CONNECT_ARGS)


def initialize_database() -> None:
    SQLModel.metadata.create_all(engine)


def session_dependency() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
