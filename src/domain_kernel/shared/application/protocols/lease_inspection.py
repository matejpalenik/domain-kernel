"""Inspect current execution ownership without claiming, extending or releasing a lease."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from domain_kernel.shared.application.idempotency.invocation import Invocation
    from domain_kernel.shared.application.idempotency.lease import Lease


@runtime_checkable
class LeaseInspection(Protocol):
    """Check the same scoped owner and expiry predicates as a fenced write."""

    async def is_current(self, *, invocation: Invocation, lease: Lease) -> bool:
        """Return whether this exact unexpired lease still owns the unfinished operation."""
        ...
