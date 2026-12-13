"""SQLAlchemy storage for case discovery."""

from __future__ import annotations

from typing import final

from sqlalchemy import (
    ForeignKeyConstraint,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.review.infrastructure.rows.scoped import _Scoped
from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_CaseDiscovery"]


@final
class _CaseDiscovery(_Scoped, SqlAlchemyBase):
    __tablename__ = "dk_review_case_discovery"
    __table_args__: tuple[ForeignKeyConstraint, ...] = (
        ForeignKeyConstraint(
            ["project_id", "model_id", "case_id"],
            ["dk_review_case.project_id", "dk_review_case.model_id", "dk_review_case.id"],
        ),
        ForeignKeyConstraint(
            ["project_id", "model_id", "alignment_id"],
            ["dk_reconciliation.project_id", "dk_reconciliation.model_id", "dk_reconciliation.id"],
        ),
    )

    case_id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str | None] = mapped_column(String)
    alignment_id: Mapped[str | None] = mapped_column(String)
