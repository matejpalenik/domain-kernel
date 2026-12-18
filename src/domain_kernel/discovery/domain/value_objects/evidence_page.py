"""A detached ordered prefix of one capture, with exact delivered evidence bytes."""

from __future__ import annotations

from dataclasses import dataclass

from domain_kernel.discovery.domain.enums.evidence_page_status import EvidencePageStatus
from domain_kernel.discovery.domain.identifiers.evidence_capture_id import EvidenceCaptureId
from domain_kernel.discovery.domain.identifiers.evidence_cursor import EvidenceCursor
from domain_kernel.discovery.domain.value_objects.evidence_entry import EvidenceEntry
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.sources.domain.coverage import CoverageUnit


@dataclass(frozen=True, slots=True, kw_only=True)
class EvidencePage:
    """A detached ordered prefix of one capture, with exact delivered evidence bytes."""

    capture_id: EvidenceCaptureId | None
    entries: tuple[EvidenceEntry, ...]
    consumed_bytes: int
    coverage: tuple[CoverageUnit, ...] | None
    next_cursor: EvidenceCursor | None
    status: EvidencePageStatus

    def __post_init__(self) -> None:
        """Freeze entries and enforce explicit terminal semantics."""
        RuntimeTypeValidation.require_exact(
            value=self.status, expected=EvidencePageStatus, field="status"
        )
        if self.capture_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.capture_id, expected=EvidenceCaptureId, field="capture id"
            )
        if self.next_cursor is not None:
            RuntimeTypeValidation.require_exact(
                value=self.next_cursor, expected=EvidenceCursor, field="next cursor"
            )
        object.__setattr__(
            self,
            "entries",
            SequenceValidation.snapshot_sequence(
                items=self.entries, item_type=EvidenceEntry, field="Evidence entries"
            ),
        )
        if self.coverage is not None:
            object.__setattr__(
                self,
                "coverage",
                SequenceValidation.snapshot_sequence(
                    items=self.coverage, item_type=CoverageUnit, field="Page coverage"
                ),
            )
        if len({item.witness_id for item in self.entries}) != len(self.entries):
            raise ValueError("Deliver each witness at most once in a page.")
        if bool(self.entries) != bool(self.consumed_bytes):
            raise ValueError("Charge bytes exactly for nonempty pages.")
        if (self.status is EvidencePageStatus.MORE) != (self.next_cursor is not None):
            raise ValueError("Supply a cursor only for a continuing page.")
        if (
            type(self.consumed_bytes) is not int
            or self.consumed_bytes < 0
            or any(item.capture_id != self.capture_id for item in self.entries)
        ):
            raise ValueError("Use one capture and a nonnegative page size.")
