"""Share one owner's lease snapshot between heartbeat and read-only inspections."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.domain.enums.evidence_read_reason import EvidenceReadReason
from domain_kernel.discovery.domain.errors.evidence_read_error import EvidenceReadError
from domain_kernel.shared.application.protocols.lease_inspection import LeaseInspection

if TYPE_CHECKING:
    from domain_kernel.shared.application.idempotency.clock import Clock
    from domain_kernel.shared.application.idempotency.invocation import Invocation
    from domain_kernel.shared.application.idempotency.lease import Lease
    from domain_kernel.shared.application.protocols.transaction import Transaction
    from domain_kernel.shared.application.protocols.unit_of_work_factory import UnitOfWorkFactory


@final
class EvidenceLease:
    """Share one owner's lease snapshot between heartbeat and read-only inspections."""

    def __init__(
        self,
        *,
        resources: UnitOfWorkFactory[Transaction],
        operation: Invocation,
        lease: Lease,
        clock: Clock | None = None,
    ) -> None:
        """Receive a claimed discovery operation without acquiring new authority."""
        self.operation = operation
        self._resources = resources
        self._lease = lease
        self._clock = clock or (lambda: datetime.now(tz=UTC))
        self._lock = asyncio.Lock()

    @property
    def current(self) -> Lease:
        """Return the snapshot for the owner's eventual release or fenced checkpoint."""
        return self._lease

    def check_expiry(self) -> None:
        """Refuse expiry even after a successful asynchronous database observation."""
        if self._clock() >= self._lease.expires_at:
            raise EvidenceReadError(reason=EvidenceReadReason.LEASE_LOST)

    async def verify(self) -> None:
        """Inspect the exact fence and release all read resources before returning."""
        async with self._lock:
            try:
                async with self._resources() as transaction, transaction.begin(read_only=True):
                    inspector = transaction.operations
                    current = isinstance(inspector, LeaseInspection) and await inspector.is_current(
                        invocation=self.operation, lease=self._lease
                    )
            except Exception as error:
                # An adapter failure cannot establish continuing authority. Do not retry
                # with the previous observation or expose adapter details to the strategy.
                if isinstance(error, EvidenceReadError):
                    raise
                raise EvidenceReadError(reason=EvidenceReadReason.LEASE_LOST) from None
            if current is not True:
                raise EvidenceReadError(reason=EvidenceReadReason.LEASE_LOST)
            self.check_expiry()

    async def renew(self) -> None:
        """Rotate the token only through the owner's existing fenced heartbeat."""
        async with self._lock:
            async with self._resources() as transaction, transaction.begin():
                renewed = await transaction.operations.renew(
                    invocation=self.operation, lease=self._lease
                )
            self._lease = renewed
