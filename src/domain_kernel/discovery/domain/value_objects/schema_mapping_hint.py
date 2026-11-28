"""Discovery schema mapping hint."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
    from domain_kernel.reference_packs.domain.contracts import MappingRelation
    from domain_kernel.reference_packs.domain.identifiers.reference_definition_id import (
        ReferenceDefinitionId,
    )


@dataclass(frozen=True, kw_only=True)
class SchemaMappingHint:
    """A proposed correspondence with no effect on approved mappings."""

    definition: DefinitionId
    reference: ReferenceDefinitionId
    relation: MappingRelation
    reason: str
