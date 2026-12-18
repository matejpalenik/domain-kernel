"""The invocation-local identity of one declared child within its owner and part."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.modeling.domain.identifiers.attribute_id import AttributeId
    from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
    from domain_kernel.shared.domain.value_objects.attribution_selector import AttributionPart


@dataclass(frozen=True, slots=True, kw_only=True)
class ProposalMember:
    """The invocation-local identity of one declared child within its owner and part."""

    owner: DefinitionId
    part: AttributionPart
    key: str
    attribute_id: AttributeId | None = None
