"""Translate a reconciliation alignment into its scoped persistence row."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.reconciliation.infrastructure.rows.alignment_row import _AlignmentRow
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from domain_kernel.reconciliation.domain.models import Alignment


@final
class AlignmentMapper:
    """Translate a reconciliation alignment into its scoped persistence row."""

    @staticmethod
    def to_row(*, alignment: Alignment) -> _AlignmentRow:
        """Build the row that links the alignment to its exact draft."""
        return _AlignmentRow(
            project_id=alignment.scope.project_id.value,
            model_id=alignment.scope.model_id.value,
            id=alignment.id.value,
            draft_id=alignment.discovery_id.value,
            content=RecordCodec.encode(value=alignment),
        )
