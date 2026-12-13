"""SQLAlchemy storage for source."""

from __future__ import annotations

from typing import final

from sqlalchemy import (
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_SourceRow"]


@final
class _SourceRow(SqlAlchemyBase):
    __tablename__ = "dk_source"
    __table_args__: tuple[UniqueConstraint, ...] = (UniqueConstraint("project_id", "name"),)

    project_id: Mapped[str] = mapped_column(ForeignKey("dk_project.id"), primary_key=True)
    identity: Mapped[str] = mapped_column(String, primary_key=True, unique=True)
    name: Mapped[str] = mapped_column(String)
    version: Mapped[int] = mapped_column(Integer)
    data: Mapped[bytes] = mapped_column(LargeBinary)
