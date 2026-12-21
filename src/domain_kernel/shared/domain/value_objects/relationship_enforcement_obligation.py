"""Require the consumer to enforce a pinned relationship."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from domain_kernel.shared.domain.validators.obligation_kind_validation import (
    ObligationKindValidation,
)
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.domain.value_objects.relationship_cardinality import (
    RelationshipCardinality,
)
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation


@dataclass(frozen=True, kw_only=True)
class RelationshipEnforcementObligation:
    """Require the consumer to enforce a pinned relationship."""

    relationship: PinnedDefinitionReference
    source: PinnedDefinitionReference | None = None
    target: PinnedDefinitionReference | None = None
    cardinality: RelationshipCardinality | None = None
    kind: Literal["relationship_enforcement"] = field(
        default="relationship_enforcement", init=False
    )

    def __post_init__(self) -> None:
        """Require the exact typed relationship reference."""
        RuntimeTypeValidation.require_exact(
            value=self.relationship, expected=PinnedDefinitionReference, field="Relationship"
        )

        if (self.source, self.target, self.cardinality) != (None, None, None) and (
            type(self.source) is not PinnedDefinitionReference
            or type(self.target) is not PinnedDefinitionReference
            or type(self.cardinality) is not RelationshipCardinality
        ):
            raise TypeError("Select a complete directed relationship")
        ObligationKindValidation.require_kind(value=self.kind, expected="relationship_enforcement")
