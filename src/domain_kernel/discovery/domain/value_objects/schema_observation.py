"""Discovery schema observation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.types.observation_modality import ObservationModality
    from domain_kernel.discovery.domain.value_objects.binding_witness import BindingWitness
    from domain_kernel.discovery.domain.value_objects.schema_record_binding import (
        SchemaRecordBinding,
    )


@dataclass(frozen=True, kw_only=True)
class SchemaObservation:
    """A checked meaning tied to the issued citations and original source roles."""

    id: str
    kind: Literal["concept", "relationship"]
    meaning: str
    source_role: str | None
    target_role: str | None
    modality: ObservationModality
    applicability: str
    qualifiers: tuple[str, ...]
    witnesses: tuple[BindingWitness, ...]
    record_binding: SchemaRecordBinding | None = None
