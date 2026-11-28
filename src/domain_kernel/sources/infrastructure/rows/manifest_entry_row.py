"""SQLAlchemy storage for manifest entry."""

from __future__ import annotations

from typing import final

from sqlalchemy import (
    ForeignKeyConstraint,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_ManifestEntryRow"]


@final
class _ManifestEntryRow(SqlAlchemyBase):
    __tablename__ = "dk_source_manifest_entry"
    __table_args__: tuple[ForeignKeyConstraint, ...] = (
        ForeignKeyConstraint(
            ["project_id", "manifest_id"],
            ["dk_source_manifest.project_id", "dk_source_manifest.identity"],
        ),
    )

    project_id: Mapped[str] = mapped_column(String, primary_key=True)
    key: Mapped[str] = mapped_column(String, primary_key=True)
    manifest_id: Mapped[str] = mapped_column(String)
