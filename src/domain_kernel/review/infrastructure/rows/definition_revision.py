"""SQLAlchemy storage for definition revision."""

from __future__ import annotations

from typing import final

from sqlalchemy import (
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.review.infrastructure.rows.scoped import _Scoped
from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_DefinitionRevision"]


@final
class _DefinitionRevision(_Scoped, SqlAlchemyBase):
    __tablename__ = "dk_definition_revision"
    __table_args__: tuple[ForeignKeyConstraint, ...] = (
        ForeignKeyConstraint(
            ["project_id", "model_id", "identity"],
            ["dk_definition.project_id", "dk_definition.model_id", "dk_definition.id"],
        ),
    )

    identity: Mapped[str] = mapped_column(String, primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)
