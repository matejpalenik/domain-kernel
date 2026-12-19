"""SQLAlchemy storage for ingestion."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from sqlalchemy import (
    LargeBinary,
    String,
    select,
)
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase
from domain_kernel.sources.infrastructure.rows.owned_payload import _OwnedPayload
from domain_kernel.sources.infrastructure.rows.revision_row import _RevisionRow

if TYPE_CHECKING:
    from sqlalchemy.sql.selectable import ScalarSelect

__all__ = ["_IngestionRow"]


@final
class _IngestionRow(_OwnedPayload, SqlAlchemyBase):
    __tablename__ = "dk_source_ingestion"

    source_id: Mapped[str] = mapped_column(String)
    revision_id: Mapped[str] = mapped_column(String)
    recorded_at: Mapped[str] = mapped_column(String)
    profile_data: Mapped[bytes | None] = mapped_column(LargeBinary)

    @classmethod
    def registered_revision(cls) -> ScalarSelect[bytes]:
        """Resolve the exact first capture without dropping an orphaned receipt."""
        return (
            select(_RevisionRow.data)
            .where(
                _RevisionRow.project_id == cls.project_id,
                _RevisionRow.source_id == cls.source_id,
                _RevisionRow.revision_id == cls.revision_id,
            )
            .correlate(cls)
            .scalar_subquery()
        )
