"""SQL storage for an append-only project history. Tables are created by Alembic."""

import os
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def database_url() -> str:
    value = os.getenv("DATABASE_URL", "sqlite:///./routeproof.db")
    if value.startswith("postgresql://"):
        return value.replace("postgresql://", "postgresql+psycopg://", 1)
    return value


def make_engine(url_override: str | None = None) -> Engine:
    url = make_url(url_override or database_url())
    sqlite = url.get_backend_name() == "sqlite"
    engine = create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"check_same_thread": False} if sqlite else {},
    )
    if sqlite:
        # SQLite defaults to off. Enforce the same history constraints in the local lab.
        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

    return engine


class Base(DeclarativeBase):
    pass


class Record(Base):
    __abstract__ = True

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class Project(Record):
    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(String(100), unique=True)


class Snapshot(Record):
    __tablename__ = "snapshots"
    __table_args__ = (
        UniqueConstraint("project_id", "id"),
        # A parent can only belong to this project, even outside the HTTP API.
        ForeignKeyConstraint(
            ["project_id", "parent_id"], ["snapshots.project_id", "snapshots.id"]
        ),
    )

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    parent_id: Mapped[int | None]
    name: Mapped[str] = mapped_column(String(100))
    topology: Mapped[dict] = mapped_column(JSON)


class Simulation(Record):
    __tablename__ = "simulations"

    snapshot_id: Mapped[int] = mapped_column(ForeignKey("snapshots.id"), index=True)
    failure: Mapped[dict] = mapped_column(JSON)
    topology: Mapped[dict] = mapped_column(JSON)


class Report(Base):
    __tablename__ = "reports"

    simulation_id: Mapped[int] = mapped_column(
        ForeignKey("simulations.id"), primary_key=True, autoincrement=False
    )
    result: Mapped[dict] = mapped_column(JSON)
