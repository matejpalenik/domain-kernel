"""Require the consumer to apply the pinned field's collection semantics."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from domain_kernel.modeling.domain.identifiers.attribute_id import AttributeId
from domain_kernel.shared.domain.validators.obligation_kind_validation import (
    ObligationKindValidation,
)
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation


@dataclass(frozen=True, kw_only=True)
class CollectionSemanticsObligation:
    """Require the consumer to apply the pinned field's collection semantics."""

    owner: PinnedDefinitionReference
    attribute: AttributeId
    required: bool = False
    minimum: int = 0
    maximum: int | None = None
    kind: Literal["collection_semantics"] = field(default="collection_semantics", init=False)

    def __post_init__(self) -> None:
        """Require the exact typed owner and attribute."""
        RuntimeTypeValidation.require_exact(
            value=self.owner, expected=PinnedDefinitionReference, field="Attribute owner"
        )
        RuntimeTypeValidation.require_exact(
            value=self.attribute, expected=AttributeId, field="Attribute"
        )
        if (
            type(self.required) is not bool
            or type(self.minimum) is not int
            or self.minimum < 0
            or (
                self.maximum is not None
                and (type(self.maximum) is not int or self.maximum < self.minimum)
            )
        ):
            raise ValueError("Select valid collection presence and bounds")
        ObligationKindValidation.require_kind(value=self.kind, expected="collection_semantics")
