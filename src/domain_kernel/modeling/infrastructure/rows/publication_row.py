"""SQLAlchemy storage for publication."""

from __future__ import annotations

from typing import final

from sqlalchemy import ForeignKeyConstraint, Integer, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_PublicationRow"]


@final
class _PublicationRow(SqlAlchemyBase):
    __tablename__ = "dk_publication"
    __table_args__: tuple[UniqueConstraint | ForeignKeyConstraint, ...] = (
        UniqueConstraint("project_id", "model_id", "id", name="dk_unique_preparation"),
        ForeignKeyConstraint(
            ["project_id", "model_id", "candidate_id"],
            ["dk_candidate.project_id", "dk_candidate.model_id", "dk_candidate.id"],
        ),
    )

    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[str] = mapped_column(String)
    model_id: Mapped[str] = mapped_column(String)
    id: Mapped[str] = mapped_column(String)
    candidate_id: Mapped[str] = mapped_column(String)
    data: Mapped[bytes] = mapped_column(LargeBinary)
