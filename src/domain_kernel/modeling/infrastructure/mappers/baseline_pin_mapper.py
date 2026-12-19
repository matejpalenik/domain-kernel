"""Translate an immutable baseline pin and its persisted fields."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.modeling.infrastructure.rows.baseline_row import _BaselineRow

if TYPE_CHECKING:
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion


@final
class BaselinePinMapper:
    """Translate an immutable baseline pin and its persisted fields."""

    @staticmethod
    def to_row(*, scope: ModelScope, pin: ModelVersion) -> _BaselineRow:
        """Build the baseline row in the selected receiving scope."""
        return _BaselineRow(
            project_id=scope.project_id.value,
            model_id=scope.model_id.value,
            source_model_id=pin.scope.model_id.value,
            version=pin.version,
            content_hash=pin.content_hash.value,
        )
