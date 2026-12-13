"""Discovery endpoint."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
    from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim


__all__ = ["_Endpoint"]


@dataclass(frozen=True, kw_only=True)
class _Endpoint:
    """A proposed relationship endpoint with its exact source occurrence."""

    name: str
    meaning: str
    anchor: Anchor
    concept: IdentifiedClaim | None = None
