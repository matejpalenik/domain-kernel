"""A citation and its exact content commitment in one invocation namespace."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.evidence_capture_id import EvidenceCaptureId
    from domain_kernel.discovery.domain.identifiers.issued_witness_id import IssuedWitnessId
    from domain_kernel.discovery.domain.types.source_role import SourceRole
    from domain_kernel.shared.identifiers.content_hash import ContentHash
    from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId
    from domain_kernel.sources.domain.identifiers.source_id import SourceId
    from domain_kernel.sources.domain.identifiers.source_revision_id import SourceRevisionId
    from domain_kernel.sources.domain.parsed import EvidenceLocator


@dataclass(frozen=True, slots=True, kw_only=True)
class IssuedEvidence:
    """A citation and its exact content commitment in one invocation namespace."""

    witness_id: IssuedWitnessId
    capture_id: EvidenceCaptureId
    source_id: SourceId
    revision_id: SourceRevisionId
    fingerprint: str
    evidence_id: EvidenceId
    locator: EvidenceLocator
    source_role: SourceRole
    citation_digest: ContentHash
    content_digest: ContentHash
    byte_length: int
    characters: int | None
    kind: str
