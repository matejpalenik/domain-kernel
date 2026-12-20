"""SQLAlchemy storage for bundle."""

from __future__ import annotations

from typing import final

from sqlalchemy import ForeignKeyConstraint, Integer, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from domain_kernel.shared.infrastructure.persistence.sqlalchemy_base import SqlAlchemyBase

__all__ = ["_BundleRow"]


@final
class _BundleRow(SqlAlchemyBase):
    __tablename__ = "dk_bundle"
    __table_args__: tuple[UniqueConstraint | ForeignKeyConstraint, ...] = (
        UniqueConstraint("project_id", "model_id", "version", name="dk_unique_model_version"),
        ForeignKeyConstraint(
            ["project_id", "model_id", "publication_id"],
            ["dk_publication.project_id", "dk_publication.model_id", "dk_publication.id"],
        ),
    )

    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[str] = mapped_column(String)
    model_id: Mapped[str] = mapped_column(String)
    id: Mapped[str] = mapped_column(String, unique=True)
    version: Mapped[str] = mapped_column(String)
    publication_id: Mapped[str] = mapped_column(String)
    content_hash: Mapped[str] = mapped_column(String)
    data: Mapped[bytes] = mapped_column(LargeBinary)
