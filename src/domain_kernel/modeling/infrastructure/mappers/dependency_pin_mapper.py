"""Translate ordered dependency pins and their persisted fields."""

from __future__ import annotations

from typing import final

from domain_kernel.modeling.domain.identifiers.model_id import ModelId
from domain_kernel.modeling.infrastructure.rows.dependency_row import _DependencyRow
from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
from domain_kernel.shared.identifiers.content_hash import ContentHash


@final
class DependencyPinMapper:
    """Translate ordered dependency pins and their persisted fields."""

    @staticmethod
    def to_row(*, scope: ModelScope, pin: ModelVersion, position: int) -> _DependencyRow:
        """Build the row for one dependency at its captured position."""
        return _DependencyRow(
            project_id=scope.project_id.value,
            model_id=scope.model_id.value,
            position=position,
            source_model_id=pin.scope.model_id.value,
            version=pin.version,
            content_hash=pin.content_hash.value,
        )

    @staticmethod
    def from_row(*, row: _DependencyRow, scope: ModelScope) -> ModelVersion:
        """Restore the pinned dependency identity and hash."""
        return ModelVersion(
            scope=ModelScope(
                project_id=scope.project_id, model_id=ModelId(value=row.source_model_id)
            ),
            version=row.version,
            content_hash=ContentHash(value=row.content_hash),
        )
