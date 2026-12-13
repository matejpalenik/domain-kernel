"""SQLAlchemy storage for validation."""

from __future__ import annotations

from typing import final

from sqlalchemy import ForeignKeyConstraint, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_ValidationRow"]


@final
class _ValidationRow(SqlAlchemyBase):
    __tablename__ = "dk_validation_report"
    __table_args__: tuple[ForeignKeyConstraint, ...] = (
        ForeignKeyConstraint(
            ["project_id", "model_id", "candidate_id"],
            ["dk_candidate.project_id", "dk_candidate.model_id", "dk_candidate.id"],
        ),
    )

    project_id: Mapped[str] = mapped_column(String, primary_key=True)
    model_id: Mapped[str] = mapped_column(String, primary_key=True)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    candidate_id: Mapped[str] = mapped_column(String)
    report: Mapped[bytes] = mapped_column(LargeBinary)
