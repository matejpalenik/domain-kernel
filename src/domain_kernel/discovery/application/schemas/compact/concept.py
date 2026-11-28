"""Discovery concept."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.compact.entry import _Entry
from domain_kernel.discovery.application.schemas.compact.text import _Text
from domain_kernel.discovery.domain.types.observation_modality import ObservationModality

__all__ = ["_Concept"]


class _Concept(_Entry):
    """A proposed concept with its meaning, applicability, and qualifications."""

    display_name: _Text
    meaning: _Text
    applicability: _Text
    qualifiers: list[_Text]
    modality: ObservationModality
