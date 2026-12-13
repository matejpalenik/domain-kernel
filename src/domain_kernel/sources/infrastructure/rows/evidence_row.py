"""SQLAlchemy storage for evidence."""

from __future__ import annotations

from typing import final

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase
from domain_kernel.sources.infrastructure.rows.owned_payload import _OwnedPayload

__all__ = ["_EvidenceRow"]


@final
class _EvidenceRow(_OwnedPayload, SqlAlchemyBase):
    __tablename__ = "dk_source_evidence"
