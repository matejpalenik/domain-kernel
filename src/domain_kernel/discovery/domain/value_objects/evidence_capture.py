"""Safe metadata for one inspected processing and its accessible inventory."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.identifiers.evidence_capture_id import EvidenceCaptureId
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.domain.coverage import CoverageUnit
from domain_kernel.sources.domain.identifiers.source_id import SourceId
from domain_kernel.sources.domain.identifiers.source_revision_id import SourceRevisionId

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.types.source_role import SourceRole


@dataclass(frozen=True, slots=True, kw_only=True)
class EvidenceCapture:
    """Safe metadata for one inspected processing and its accessible inventory."""

    id: EvidenceCaptureId
    source_id: SourceId
    revision_id: SourceRevisionId
    processing_fingerprint: str
    source_role: SourceRole
    coverage: tuple[CoverageUnit, ...] | None
    evidence_count: int

    def __post_init__(self) -> None:
        """Freeze only the approved coverage inventory."""
        RuntimeTypeValidation.require_exact(value=self.id, expected=EvidenceCaptureId, field="id")
        RuntimeTypeValidation.require_exact(
            value=self.source_id, expected=SourceId, field="source id"
        )
        RuntimeTypeValidation.require_exact(
            value=self.revision_id, expected=SourceRevisionId, field="revision id"
        )
        TextValidation.require_text(
            value=self.processing_fingerprint, field="Processing fingerprint"
        )
        if self.coverage is not None:
            object.__setattr__(
                self,
                "coverage",
                SequenceValidation.snapshot_sequence(
                    items=self.coverage, item_type=CoverageUnit, field="Evidence coverage"
                ),
            )
        if self.source_role not in (
            "policy",
            "observed_practice",
            "template",
            "reference",
            "unknown",
        ):
            raise ValueError("Use a supported source role.")
        if type(self.evidence_count) is not int or self.evidence_count < 0:
            raise ValueError("Use a nonnegative evidence count.")
