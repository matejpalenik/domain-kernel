"""Small immutable terminal observations retained independently of subsequent attempts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.enums.run_status import RunStatus
from domain_kernel.discovery.domain.value_objects.discovery_failure import DiscoveryFailure
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.sources.domain.models import SourceRevision

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.reconciliation.domain.identifiers.alignment_id import AlignmentId
    from domain_kernel.shared.identifiers.content_hash import ContentHash


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscoveryOutcome:
    """Identify an attempt without copying source material or the model graph."""

    run_id: DiscoveryRunId
    version: int
    status: RunStatus
    discovery_id: DiscoveryDraftId | None
    reconciliation_id: AlignmentId | None
    profile: str | None
    strategy: str
    instructions: ContentHash
    sources: tuple[SourceRevision, ...]
    failures: tuple[DiscoveryFailure, ...]

    def __post_init__(self) -> None:
        """Only terminal checkpoints describe an outcome."""
        if self.version < 1 or self.status in (
            RunStatus.INGESTING,
            RunStatus.EXTRACTING,
            RunStatus.RECONCILING,
        ):
            raise ValueError("Inspect a terminal discovery checkpoint.")
        for name, items, item_type in (
            ("sources", self.sources, SourceRevision),
            ("failures", self.failures, DiscoveryFailure),
        ):
            object.__setattr__(
                self,
                name,
                SequenceValidation.snapshot_sequence(items=items, item_type=item_type, field=name),
            )
