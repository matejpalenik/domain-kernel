"""Translate evidence citations and retained excerpts into persistence rows."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.sources.infrastructure.rows.evidence_row import _EvidenceRow
from domain_kernel.sources.infrastructure.rows.excerpt_row import _ExcerptRow

if TYPE_CHECKING:
    from domain_kernel.sources.domain.models import (
        Evidence,
        RetainedExcerpt,
    )


@final
class SourceEvidenceMapper:
    """Translate evidence citations and retained excerpts into persistence rows."""

    @staticmethod
    def evidence_row(*, evidence: Evidence) -> _EvidenceRow:
        """Build one citation row from its exact captured identity."""
        return _EvidenceRow(
            project_id=evidence.source.project_id.value,
            identity=evidence.id.value,
            data=RecordCodec.encode(value=evidence),
        )

    @staticmethod
    def excerpt_row(*, excerpt: RetainedExcerpt) -> _ExcerptRow:
        """Build the retained excerpt row for its exact citation."""
        evidence = excerpt.evidence
        return _ExcerptRow(
            project_id=evidence.source.project_id.value,
            identity=evidence.id.value,
            data=RecordCodec.encode(value=excerpt),
        )
