"""SQLAlchemy storage for candidate."""

from __future__ import annotations

from typing import final

from sqlalchemy import ForeignKeyConstraint, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_CandidateRow"]


@final
class _CandidateRow(SqlAlchemyBase):
    __tablename__ = "dk_candidate"
    __table_args__: tuple[ForeignKeyConstraint, ...] = (
        ForeignKeyConstraint(["project_id", "model_id"], ["dk_model.project_id", "dk_model.id"]),
    )

    project_id: Mapped[str] = mapped_column(String, primary_key=True)
    model_id: Mapped[str] = mapped_column(String, primary_key=True)
    id: Mapped[str] = mapped_column(String, primary_key=True)
    candidate: Mapped[bytes] = mapped_column(LargeBinary)
    review: Mapped[bytes] = mapped_column(LargeBinary)
