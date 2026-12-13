"""Discovery span concept."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.span_entry import _SpanEntry
from domain_kernel.discovery.application.schemas.compact.text import _Text
from domain_kernel.discovery.domain.types.observation_modality import ObservationModality

__all__ = ["_SpanConcept"]


class _SpanConcept(_SpanEntry):
    """A concept described against issued span IDs before evidence binding."""

    display_name: _Text
    meaning: _Text
    applicability: _Text
    qualifiers: list[_Text]
    modality: ObservationModality
