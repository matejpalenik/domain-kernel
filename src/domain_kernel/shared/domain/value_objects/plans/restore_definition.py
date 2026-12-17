"""Propose the last authored content under a retired identity."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Literal

from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.shared.domain.validators.definition_support_validation import support_basis
from domain_kernel.shared.domain.value_objects.definition_support import ProposedSupport
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.domain.models import Evidence

if TYPE_CHECKING:
    from domain_kernel.shared.domain.entities.definition import Definition


@dataclass(frozen=True, kw_only=True)
class RestoreDefinition:
    """Propose the last authored content under a retired identity."""

    before: Definition
    reason: str
    proposed_support: ProposedSupport | None = field(
        default=None, metadata={"workspace_only": True}
    )
    evidence: tuple[Evidence, ...] = field(default=(), metadata={"workspace_only": True})
    kind: Literal["restore_definition"] = field(default="restore_definition", init=False)

    def __post_init__(self) -> None:
        """Select a retained tombstone and a new review reason."""
        if self.proposed_support is not None and type(self.proposed_support) is not ProposedSupport:
            raise TypeError("Propose unreviewed support")
        if self.evidence and self.proposed_support is None:
            raise ValueError("Propose support with replacement evidence")
        object.__setattr__(
            self,
            "evidence",
            SequenceValidation.snapshot_sequence(
                items=self.evidence, item_type=Evidence, field="Support evidence"
            ),
        )
        TextValidation.require_text(value=self.reason, field="Restoration reason")

        if self.before.status is not DefinitionStatus.RETIRED or self.kind != "restore_definition":
            raise ValueError("Restore an inspected retired definition")

    def draft(self) -> Definition:
        """Prepare the next revision with no active replacement lineage."""
        return replace(
            self.before,
            revision=self.before.revision + 1,
            support=None,
            evidence=self.before.evidence if self.proposed_support is None else self.evidence,
            basis=self.before.basis
            if self.proposed_support is None
            else support_basis(self.proposed_support),
            status=DefinitionStatus.PROPOSED,
            replacement_ids=(),
            rationale=self.reason,
        )
