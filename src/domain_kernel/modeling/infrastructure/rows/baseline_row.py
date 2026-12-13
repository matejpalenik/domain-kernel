"""SQLAlchemy storage for baseline."""

from __future__ import annotations

from typing import final

from sqlalchemy import ForeignKeyConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_BaselineRow"]


@final
class _BaselineRow(SqlAlchemyBase):
    __tablename__ = "dk_model_baseline"
    __table_args__: tuple[ForeignKeyConstraint, ...] = (
        ForeignKeyConstraint(["project_id", "model_id"], ["dk_model.project_id", "dk_model.id"]),
        ForeignKeyConstraint(
            ["project_id", "source_model_id", "version"],
            ["dk_bundle.project_id", "dk_bundle.model_id", "dk_bundle.version"],
        ),
    )

    project_id: Mapped[str] = mapped_column(String, primary_key=True)
    model_id: Mapped[str] = mapped_column(String, primary_key=True)
    source_model_id: Mapped[str] = mapped_column(String)
    version: Mapped[str] = mapped_column(String)
    content_hash: Mapped[str] = mapped_column(String)
