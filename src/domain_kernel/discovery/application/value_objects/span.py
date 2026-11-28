"""Discovery span."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.value_objects.binding_witness import BindingWitness

if TYPE_CHECKING:
    from domain_kernel.sources.domain.models import Evidence


@dataclass(frozen=True, kw_only=True, slots=True)
class Span:
    """An exact occurrence within the original captured excerpt, not a file offset."""

    id: str
    passage: int
    start: int
    end: int
    evidence: Evidence
    quote: str
    scope: tuple[int, ...] = ()
    heading: bool = False
    row: int | None = None
    column: int | None = None

    def witness(self) -> BindingWitness:
        """Return the existing review representation of this exact occurrence."""
        return BindingWitness(evidence=self.evidence, quote=self.quote)

    def receipt(self) -> dict[str, str | int]:
        """Keep the original capture identity alongside its slice offsets."""
        return {
            "id": self.id,
            "passage": self.passage,
            "start": self.start,
            "end": self.end,
            "evidence_id": self.evidence.id.value,
            "processing_fingerprint": self.evidence.processing.fingerprint,
        }
