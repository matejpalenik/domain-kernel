"""Discovery source checkpoint."""

from __future__ import annotations

from dataclasses import dataclass

from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
from domain_kernel.discovery.domain.value_objects.discovery_failure import DiscoveryFailure
from domain_kernel.reconciliation.domain.identifiers.alignment_id import AlignmentId
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.sources.domain.models import SourceRevision


@dataclass(frozen=True, kw_only=True)
class SourceCheckpoint:
    """Progress on one immutable input, retained independently of the worker."""

    source: SourceRevision
    draft_id: DiscoveryDraftId | None = None
    alignment_id: AlignmentId | None = None
    failure: DiscoveryFailure | None = None

    def __post_init__(self) -> None:
        """Keep each checkpoint attached to its exact source and ordered effects."""
        RuntimeTypeValidation.require_exact(
            value=self.source, expected=SourceRevision, field="Checkpoint source"
        )
        if self.draft_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.draft_id, expected=DiscoveryDraftId, field="Draft ID"
            )

        if self.alignment_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.alignment_id, expected=AlignmentId, field="Alignment ID"
            )
            if self.draft_id is None or self.failure is not None:
                raise ValueError("Finish the exact draft before completing its alignment.")

        if self.failure is not None:
            RuntimeTypeValidation.require_exact(
                value=self.failure, expected=DiscoveryFailure, field="Checkpoint failure"
            )
            if self.failure.source != self.source:
                raise ValueError("Record failure against this exact source revision.")
