"""SQLAlchemy storage for definition identity."""

from __future__ import annotations

from typing import final

from sqlalchemy import (
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.review.infrastructure.rows.scoped import _Scoped
from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_DefinitionIdentity"]


@final
class _DefinitionIdentity(_Scoped, SqlAlchemyBase):
    __tablename__ = "dk_definition"
    __table_args__: tuple[ForeignKeyConstraint | UniqueConstraint, ...] = (
        ForeignKeyConstraint(["project_id", "model_id"], ["dk_model.project_id", "dk_model.id"]),
        UniqueConstraint("project_id", "model_id", "name", name="dk_definition_model_name"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    current_revision: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String)
