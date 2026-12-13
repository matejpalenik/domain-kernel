"""Discovery held relationship."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.value_objects.binding_witness import BindingWitness
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.shared.domain.value_objects.relation_type_ref import RelationTypeRef
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True, kw_only=True)
class HeldRelationship:
    """A verified source claim whose directed participants still need review."""

    claim_id: str
    predicate: str
    source: str
    target: str
    meaning: str
    reason: str
    evidence: Sequence[BindingWitness]
    conditions: Sequence[str] = ()
    exceptions: Sequence[str] = ()
    dependency_ids: Sequence[DefinitionId] = ()
    relation_type: RelationTypeRef | None = None

    def __post_init__(self) -> None:
        """Retain the original ordered assertion and its issued citations."""
        for value in (
            self.claim_id,
            self.predicate,
            self.source,
            self.target,
            self.meaning,
            self.reason,
        ):
            TextValidation.require_text(value=value, field="Held relationship")

        if self.relation_type is not None:
            RuntimeTypeValidation.require_exact(
                value=self.relation_type, expected=RelationTypeRef, field="Relation type"
            )

        evidence = SequenceValidation.snapshot_sequence(
            items=self.evidence, item_type=BindingWitness, field="Held evidence"
        )
        if not evidence:
            raise ValueError("Supply evidence for the held relationship.")

        object.__setattr__(self, "evidence", evidence)
        object.__setattr__(
            self,
            "dependency_ids",
            SequenceValidation.snapshot_sequence(
                items=self.dependency_ids,
                item_type=DefinitionId,
                field="Held concept dependencies",
            ),
        )
        for name in ("conditions", "exceptions"):
            values = self.conditions if name == "conditions" else self.exceptions
            object.__setattr__(
                self,
                name,
                SequenceValidation.snapshot_sequence(items=values, item_type=str, field=name),
            )
