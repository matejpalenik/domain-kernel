"""SQLAlchemy storage for retained document."""

from __future__ import annotations

from typing import final

from sqlalchemy import (
    ForeignKeyConstraint,
    LargeBinary,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_RetainedDocumentRow"]


@final
class _RetainedDocumentRow(SqlAlchemyBase):
    __tablename__ = "dk_source_document"
    __table_args__: tuple[ForeignKeyConstraint, ...] = (
        ForeignKeyConstraint(
            ["project_id", "source_id", "revision_id"],
            [
                "dk_source_revision.project_id",
                "dk_source_revision.source_id",
                "dk_source_revision.revision_id",
            ],
        ),
    )

    project_id: Mapped[str] = mapped_column(String, primary_key=True)
    source_id: Mapped[str] = mapped_column(String, primary_key=True)
    revision_id: Mapped[str] = mapped_column(String, primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String, primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
