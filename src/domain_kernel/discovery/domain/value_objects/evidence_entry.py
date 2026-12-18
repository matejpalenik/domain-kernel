"""Exact issued text, typed cells or graph at the locator carried by the part."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.identifiers.evidence_capture_id import EvidenceCaptureId
from domain_kernel.discovery.domain.identifiers.issued_witness_id import IssuedWitnessId
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId
from domain_kernel.sources.domain.identifiers.source_id import SourceId
from domain_kernel.sources.domain.identifiers.source_revision_id import SourceRevisionId
from domain_kernel.sources.domain.parsed import ParsedGraph, ParsedPart, ParsedTable, ParsedText

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.types.source_role import SourceRole


@dataclass(frozen=True, slots=True, kw_only=True)
class EvidenceEntry:
    """Exact issued text, typed cells or graph at the locator carried by the part."""

    witness_id: IssuedWitnessId
    capture_id: EvidenceCaptureId
    source_id: SourceId
    revision_id: SourceRevisionId
    evidence_id: EvidenceId
    source_role: SourceRole
    part: ParsedPart = field(repr=False)

    def __post_init__(self) -> None:
        """Keep every coordinate nominal and restrict content to frozen source parts."""
        RuntimeTypeValidation.require_exact(
            value=self.witness_id, expected=IssuedWitnessId, field="witness id"
        )
        RuntimeTypeValidation.require_exact(
            value=self.capture_id, expected=EvidenceCaptureId, field="capture id"
        )
        RuntimeTypeValidation.require_exact(
            value=self.source_id, expected=SourceId, field="source id"
        )
        RuntimeTypeValidation.require_exact(
            value=self.revision_id, expected=SourceRevisionId, field="revision id"
        )
        RuntimeTypeValidation.require_exact(
            value=self.evidence_id, expected=EvidenceId, field="evidence id"
        )
        if type(self.part) not in (ParsedText, ParsedTable, ParsedGraph):
            raise TypeError("Supply exact normalized evidence.")
        if self.source_role not in (
            "policy",
            "observed_practice",
            "template",
            "reference",
            "unknown",
        ):
            raise ValueError("Use a supported source role.")
