"""Discovery candidate."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.application.schemas.claims.anchor import Anchor


@dataclass(frozen=True, kw_only=True)
class HeldEndpointCandidate:
    """An exact approved identity or proposed occurrence with its labels and scope."""

    key: str
    name: str
    terms: tuple[str, ...]
    meaning: str
    evidence: tuple[Anchor, ...] = ()

    def packet(self) -> dict[str, object]:
        """Expose the key and meaning without releasing unrelated evidence."""
        return {"key": self.key, "name": self.name, "labels": self.terms, "meaning": self.meaning}
