"""SQLAlchemy storage for ingestion."""

from __future__ import annotations

from typing import final

from sqlalchemy import (
    LargeBinary,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase
from domain_kernel.sources.infrastructure.rows.owned_payload import _OwnedPayload

__all__ = ["_IngestionRow"]


@final
class _IngestionRow(_OwnedPayload, SqlAlchemyBase):
    __tablename__ = "dk_source_ingestion"

    source_id: Mapped[str] = mapped_column(String)
    revision_id: Mapped[str] = mapped_column(String)
    recorded_at: Mapped[str] = mapped_column(String)
    profile_data: Mapped[bytes | None] = mapped_column(LargeBinary)
