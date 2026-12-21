"""Require the consumer to enforce a pinned reference target."""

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
class ReferenceTargetObligation:
    """Require the consumer to enforce a pinned reference target."""

    owner: PinnedDefinitionReference
    attribute: AttributeId
    target: PinnedDefinitionReference | None = None
    kind: Literal["reference_target"] = field(default="reference_target", init=False)

    def __post_init__(self) -> None:
        """Require the exact typed owner and attribute."""
        RuntimeTypeValidation.require_exact(
            value=self.owner, expected=PinnedDefinitionReference, field="Attribute owner"
        )
        RuntimeTypeValidation.require_exact(
            value=self.attribute, expected=AttributeId, field="Attribute"
        )

        if self.target is not None and type(self.target) is not PinnedDefinitionReference:
            raise TypeError("Select a pinned reference target")
        ObligationKindValidation.require_kind(value=self.kind, expected="reference_target")
