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
    _pending: set[asyncio.Task[object]] = field(default_factory=set, init=False)
    _cancelling: set[asyncio.Task[object]] = field(default_factory=set, init=False)

    async def run_pending[T](self, *, operation: Coroutine[object, object, T]) -> T:
        """Keep caller cancellation independent of resolver cleanup and uncancel()."""
        work = self.loop.create_task(operation)
        self._pending.add(work)
        try:
            return await asyncio.shield(work)
        except asyncio.CancelledError:
            self._cancel_once(work=work)
            # A second cancellation must not leave the resolver running after return.
            while not work.done():
                with suppress(asyncio.CancelledError):
                    _ = await asyncio.wait((work,))
            if not work.cancelled():
                _ = work.exception()
            raise
        finally:
            self._pending.discard(work)
            self._cancelling.discard(work)

    def _cancel_once(self, *, work: asyncio.Task[object]) -> None:
        """Share one cancellation across reader revocation and the read's caller.

        A resolver can clear its own cancellation before releasing its resources.
        """
        if work not in self._cancelling:
            self._cancelling.add(work)
            _ = work.cancel()

    async def cancel_pending(self) -> None:
        """Drain every live resolver without forwarding cancellation into its cleanup."""
        pending = tuple(self._pending)
        if not pending:
            return
        for work in pending:
            self._cancel_once(work=work)
        drained = asyncio.gather(*pending, return_exceptions=True)
        try:
            _ = await asyncio.shield(drained)
        except asyncio.CancelledError:
            while not drained.done():
                with suppress(asyncio.CancelledError):
                    _ = await asyncio.shield(drained)
            raise

    def check_capacity(self) -> None:
        """Reject excess reads before admitting work."""
        maximum = self.ledger.manifest.limits.max_concurrent_reads
        if len(self._pending) >= maximum:
            raise EvidenceReadError(reason=EvidenceReadReason.CONCURRENT_READ_LIMIT, limit=maximum)

    def check(self) -> None:
        """Check local deadline and the last observed lease expiry."""
        if self.loop.time() >= self.deadline:
            raise EvidenceReadError(reason=EvidenceReadReason.DEADLINE_EXCEEDED)
        self.lease.check_expiry()
