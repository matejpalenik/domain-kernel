"""Translate model catalog columns and detached model information."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, final

from domain_kernel.modeling.domain.enums.model_kind import ModelKind
from domain_kernel.modeling.domain.identifiers.model_id import ModelId
from domain_kernel.modeling.domain.models import ModelInfo, ReferencePackPin
from domain_kernel.projects.domain.identifiers.project_id import ProjectId
from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.infrastructure.persistence.catalog_fields import catalog_values

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
    from domain_kernel.shared.infrastructure.persistence.rows.model_row import ModelRow


@final
class ModelInfoMapper:
    """Translate model catalog columns and detached model information."""

    @staticmethod
    def from_row(
        *,
        row: ModelRow,
        pack: ReferencePackPin | None,
        dependencies: Sequence[ModelVersion],
        baseline: ModelVersion | None,
    ) -> ModelInfo:
        """Build a detached model snapshot from its row and exact pinned resources."""
        with catalog_values():
            return ModelInfo(
                scope=ModelScope(
                    project_id=ProjectId(value=row.project_id),
                    model_id=ModelId(value=row.id),
                ),
                name=row.name,
                display_name=row.display_name,
                description=row.description,
                kind=ModelKind(row.kind),
                created_at=datetime.fromisoformat(row.created_at),
                revision=row.revision,
                reference_pack=pack,
                dependencies=dependencies,
                baseline=baseline,
            )

    @staticmethod
    def to_values(*, info: ModelInfo) -> dict[str, str | int]:
        """Return the columns for a new model workspace."""
        return {
            "project_id": info.scope.project_id.value,
            "id": info.scope.model_id.value,
            "name": info.name,
            "display_name": info.display_name,
            "description": info.description,
            "kind": info.kind.value,
            "revision": info.revision,
            "created_at": info.created_at.isoformat(),
        }
