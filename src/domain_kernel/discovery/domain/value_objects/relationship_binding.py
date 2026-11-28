"""Discovery relationship binding."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.value_objects.binding_witness import BindingWitness
from domain_kernel.discovery.domain.value_objects.endpoint_binding import EndpointBinding
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True, kw_only=True)
class RelationshipBinding:
    """A directed claim with its evidence, resolved proposal, or review reason."""

    claim_id: str
    relationship_id: DefinitionId | None
    source: EndpointBinding | None
    target: EndpointBinding | None
    evidence: Sequence[BindingWitness] = ()
    identity_evidence: Sequence[BindingWitness] = ()
    origin_claim_ids: Sequence[str] = ()
    reason: str | None = None
    previous_source: EndpointBinding | None = None
    previous_target: EndpointBinding | None = None

    def __post_init__(self) -> None:
        """Require exact participants for any emitted relationship definition."""
        TextValidation.require_text(value=self.claim_id, field="Relationship claim")
        for endpoint in (self.source, self.target, self.previous_source, self.previous_target):
            if endpoint is not None:
                RuntimeTypeValidation.require_exact(
                    value=endpoint, expected=EndpointBinding, field="Endpoint binding"
                )

        if self.relationship_id is not None:
            RuntimeTypeValidation.require_exact(
                value=self.relationship_id, expected=DefinitionId, field="Relationship"
            )
            if any(e is None or e.definition_id is None for e in (self.source, self.target)):
                raise ValueError("Bind both endpoints of the relationship.")

            if self.reason is not None or not self.evidence:
                raise ValueError("Supply verified evidence for the emitted relationship.")
        elif self.reason is None:
            raise ValueError("Explain why the relationship was held.")
        else:
            TextValidation.require_text(value=self.reason, field="Held relationship reason")

        for name in ("evidence", "identity_evidence"):
            value = self.evidence if name == "evidence" else self.identity_evidence
            object.__setattr__(
                self,
                name,
                SequenceValidation.snapshot_sequence(
                    items=value, item_type=BindingWitness, field=name
                ),
            )

        object.__setattr__(
            self,
            "origin_claim_ids",
            SequenceValidation.snapshot_sequence(
                items=self.origin_claim_ids, item_type=str, field="Claim origins"
            ),
        )
