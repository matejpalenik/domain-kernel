"""Discovery mappings."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.evidence.mapping import Mapping
from domain_kernel.discovery.application.schemas.model.record import _Record


class Mappings(_Record):
    """Semantic correspondences proposed for expert review."""

    suggestions: list[Mapping]
