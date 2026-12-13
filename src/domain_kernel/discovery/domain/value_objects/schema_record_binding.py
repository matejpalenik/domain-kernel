"""Discovery schema record binding."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.binding_witness import BindingWitness


@dataclass(frozen=True, kw_only=True)
class SchemaRecordBinding:
    """Verified role witnesses and the anchor for their owning source record."""

    anchor: BindingWitness
    source: BindingWitness
    target: BindingWitness
