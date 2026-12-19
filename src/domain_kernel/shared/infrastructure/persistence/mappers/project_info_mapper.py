"""Translate project catalog columns and detached project information."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, final

from domain_kernel.projects.domain.identifiers.project_id import ProjectId
from domain_kernel.projects.domain.project_info import ProjectInfo
from domain_kernel.shared.infrastructure.persistence.catalog_fields import catalog_values

if TYPE_CHECKING:
    from domain_kernel.shared.infrastructure.persistence.rows.project_row import ProjectRow


@final
class ProjectInfoMapper:
    """Translate project catalog columns and detached project information."""

    @staticmethod
    def from_row(*, row: ProjectRow) -> ProjectInfo:
        """Convert the persisted project row into detached SDK metadata."""
        with catalog_values():
            return ProjectInfo(
                id=ProjectId(value=row.id),
                name=row.name,
                display_name=row.display_name,
                created_at=datetime.fromisoformat(row.created_at),
            )

    @staticmethod
    def to_values(*, project: ProjectInfo) -> dict[str, str]:
        """Return the columns for a new project catalog entry."""
        return {
            "id": project.id.value,
            "name": project.name,
            "display_name": project.display_name,
            "created_at": project.created_at.isoformat(),
        }
