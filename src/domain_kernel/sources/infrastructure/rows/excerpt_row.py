"""SQLAlchemy storage for excerpt."""

from __future__ import annotations

from typing import final

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase
from domain_kernel.sources.infrastructure.rows.owned_payload import _OwnedPayload

__all__ = ["_ExcerptRow"]


@final
class _ExcerptRow(_OwnedPayload, SqlAlchemyBase):
    __tablename__ = "dk_source_excerpt"
