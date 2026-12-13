"""Discovery repair projection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
    from domain_kernel.discovery.application.schemas.endpoints.binding_envelope import (
        BindingEnvelope,
    )


@dataclass(frozen=True, kw_only=True)
class RepairProjection:
    """Final SDK rows and their independent concept identity handoff."""

    rows: list[IdentifiedClaim]
    binding: BindingEnvelope
