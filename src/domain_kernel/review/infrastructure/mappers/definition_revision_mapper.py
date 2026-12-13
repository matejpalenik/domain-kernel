"""Translate definition revisions and the persisted identity reservation."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.review.infrastructure.rows.definition_revision import _DefinitionRevision
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from domain_kernel.shared.domain.entities.definition import Definition


@final
class DefinitionRevisionMapper:
    """Translate definition revisions and the persisted identity reservation."""

    @staticmethod
    def reservation_values(*, definition: Definition) -> dict[str, str | int]:
        """Return the columns for an unused definition name reservation."""
        return {
            "project_id": definition.scope.project_id.value,
            "model_id": definition.scope.model_id.value,
            "id": definition.id.value,
            "name": definition.name,
            "current_revision": 0,
            "status": DefinitionStatus.PROPOSED.value,
        }

    @staticmethod
    def to_row(*, definition: Definition) -> _DefinitionRevision:
        """Build the exact immutable definition revision row."""
        return _DefinitionRevision(
            project_id=definition.scope.project_id.value,
            model_id=definition.scope.model_id.value,
            identity=definition.id.value,
            revision=definition.revision,
            content=RecordCodec.encode(value=definition),
        )
