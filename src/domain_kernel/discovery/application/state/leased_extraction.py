"""Track the current lease for one captured extraction invocation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.shared.application.idempotency.invocation import Invocation
    from domain_kernel.shared.application.idempotency.lease import Lease

__all__ = ["_LeasedExtraction"]


@dataclass(kw_only=True)
class _LeasedExtraction:
    """Track the current lease for one captured extraction invocation."""

    invocation: Invocation
    lease: Lease
