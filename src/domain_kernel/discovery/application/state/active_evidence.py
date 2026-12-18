"""Hold the live gate, resources and limits until invocation revocation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.enums.evidence_read_reason import EvidenceReadReason
from domain_kernel.discovery.domain.errors.evidence_read_error import EvidenceReadError

if TYPE_CHECKING:
    import asyncio

    from domain_kernel.discovery.application.state.evidence_cache import EvidenceCache
    from domain_kernel.discovery.application.state.evidence_lease import EvidenceLease
    from domain_kernel.discovery.application.state.evidence_ledger import EvidenceLedger
    from domain_kernel.discovery.application.value_objects.measured_entry import MeasuredEntry
    from domain_kernel.discovery.domain.value_objects.evidence_context import EvidenceContext


@dataclass(slots=True, kw_only=True)
class ActiveEvidence:
    """Hold the live gate, resources and limits until invocation revocation."""

    ledger: EvidenceLedger
    cache: EvidenceCache
    lease: EvidenceLease
    deadline: float
    loop: asyncio.AbstractEventLoop
    context: EvidenceContext
    pending: set[asyncio.Task[tuple[MeasuredEntry, ...]]] = field(default_factory=set)

    def check_capacity(self) -> None:
        """Reject excess reads before admitting work."""
        maximum = self.ledger.manifest.limits.max_concurrent_reads
        if len(self.pending) >= maximum:
            raise EvidenceReadError(reason=EvidenceReadReason.CONCURRENT_READ_LIMIT, limit=maximum)

    def check(self) -> None:
        """Check local deadline and the last observed lease expiry."""
        if self.loop.time() >= self.deadline:
            raise EvidenceReadError(reason=EvidenceReadReason.DEADLINE_EXCEEDED)
        self.lease.check_expiry()
