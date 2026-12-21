"""Translate publication preparations into scoped persistence rows."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.modeling.infrastructure.rows.publication_row import _PublicationRow
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from domain_kernel.modeling.domain.publications import PreparedPublication


@final
class PublicationMapper:
    """Translate publication preparations into scoped persistence rows."""

    @staticmethod
    def to_row(*, publication: PreparedPublication) -> _PublicationRow:
        """Build the preparation row from the exact inspected publication."""
        return _PublicationRow(
            project_id=publication.scope.project_id.value,
            model_id=publication.scope.model_id.value,
            id=publication.id.value,
            candidate_id=publication.candidate.id.value,
            data=RecordCodec.encode(value=publication),
        )
