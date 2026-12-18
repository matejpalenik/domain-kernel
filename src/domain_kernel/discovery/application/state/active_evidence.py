"""Hold the live gate, resources and limits until invocation revocation."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.enums.evidence_read_reason import EvidenceReadReason
from domain_kernel.discovery.domain.errors.evidence_read_error import EvidenceReadError

if TYPE_CHECKING:
    from collections.abc import Coroutine

    from domain_kernel.discovery.application.state.evidence_cache import EvidenceCache
    from domain_kernel.discovery.application.state.evidence_lease import EvidenceLease
    from domain_kernel.discovery.application.state.evidence_ledger import EvidenceLedger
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
    pending: set[asyncio.Task[object]] = field(default_factory=set)

    async def run_pending[T](self, *, operation: Coroutine[object, object, T]) -> T:
        """Keep caller cancellation independent of resolver cleanup and uncancel()."""
        work = self.loop.create_task(operation)
        self.pending.add(work)
        try:
            return await asyncio.shield(work)
        except asyncio.CancelledError:
            _ = work.cancel()
            # A second cancellation must not leave the resolver running after return.
            while not work.done():
                with suppress(asyncio.CancelledError):
                    _ = await asyncio.wait((work,))
            if not work.cancelled():
                _ = work.exception()
            raise
        finally:
            self.pending.discard(work)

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
