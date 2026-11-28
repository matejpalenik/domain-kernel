"""SQLAlchemy storage for dependency."""

from __future__ import annotations

from typing import final

from sqlalchemy import ForeignKeyConstraint, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_DependencyRow"]


@final
class _DependencyRow(SqlAlchemyBase):
    __tablename__ = "dk_model_dependency"
    __table_args__: tuple[ForeignKeyConstraint | UniqueConstraint, ...] = (
        ForeignKeyConstraint(["project_id", "model_id"], ["dk_model.project_id", "dk_model.id"]),
        ForeignKeyConstraint(
            ["project_id", "source_model_id", "version"],
            ["dk_bundle.project_id", "dk_bundle.model_id", "dk_bundle.version"],
        ),
        UniqueConstraint("project_id", "model_id", "source_model_id"),
    )

    project_id: Mapped[str] = mapped_column(String, primary_key=True)
    model_id: Mapped[str] = mapped_column(String, primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_model_id: Mapped[str] = mapped_column(String)
    version: Mapped[str] = mapped_column(String)
    content_hash: Mapped[str] = mapped_column(String)
