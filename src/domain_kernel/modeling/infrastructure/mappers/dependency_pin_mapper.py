"""Translate ordered dependency pins and their persisted fields."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.modeling.infrastructure.rows.dependency_row import _DependencyRow

if TYPE_CHECKING:
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion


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
