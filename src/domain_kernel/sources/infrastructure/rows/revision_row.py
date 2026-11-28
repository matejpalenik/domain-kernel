"""SQLAlchemy storage for revision."""

from __future__ import annotations

from typing import final

from sqlalchemy import (
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_RevisionRow"]


@final
class _RevisionRow(SqlAlchemyBase):
    __tablename__ = "dk_source_revision"
    __table_args__: tuple[ForeignKeyConstraint | UniqueConstraint, ...] = (
        ForeignKeyConstraint(
            ["project_id", "source_id"],
            ["dk_source.project_id", "dk_source.identity"],
        ),
        UniqueConstraint("project_id", "source_id", "revision_id"),
    )

    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[str] = mapped_column(String)
    source_id: Mapped[str] = mapped_column(String)
    revision_id: Mapped[str] = mapped_column(String)
    data: Mapped[bytes] = mapped_column(LargeBinary)
