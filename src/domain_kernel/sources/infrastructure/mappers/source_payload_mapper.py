"""Translate normalized sources and retained documents into scoped rows."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.sources.infrastructure.rows.parsed_payload_row import _ParsedPayloadRow
from domain_kernel.sources.infrastructure.rows.retained_document_row import _RetainedDocumentRow

if TYPE_CHECKING:
    from domain_kernel.sources.domain.models import (
        SourceRevision,
    )
    from domain_kernel.sources.domain.parsed import ParsedPayload
    from domain_kernel.sources.domain.statements import StatementPayload


@final
class SourcePayloadMapper:
    """Translate normalized sources and retained documents into scoped rows."""

    @staticmethod
    def payload_row(
        *, revision: SourceRevision, payload: ParsedPayload | StatementPayload
    ) -> _ParsedPayloadRow:
        """Build the normalized payload row for the captured revision."""
        return _ParsedPayloadRow(
            project_id=revision.project_id.value,
            source_id=revision.source_id.value,
            revision_id=revision.revision_id.value,
            data=RecordCodec.encode(value=payload),
        )

    @staticmethod
    def document_row(
        *, identity: tuple[str, str, str, str], encoded: bytes
    ) -> _RetainedDocumentRow:
        """Build the retained document row for the exact processing identity."""
        return _RetainedDocumentRow(
            project_id=identity[0],
            source_id=identity[1],
            revision_id=identity[2],
            fingerprint=identity[3],
            data=encoded,
        )
