"""Discovery proposal."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.value_objects.extraction_provenance import ExtractionProvenance
from domain_kernel.review.domain.identifiers.proposal_id import ProposalId
from domain_kernel.shared.domain.enums.evidence_basis import EvidenceBasis
from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.sources.domain.models import Evidence

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.discovery.domain.value_objects.schema_review_evidence import (
        SchemaReviewEvidence,
    )
    from domain_kernel.shared.domain.entities.definition import Definition


@dataclass(frozen=True, kw_only=True)
class Proposal:
    """One validated candidate definition awaiting a review decision."""

    id: ProposalId
    scope: ModelScope
    definition: Definition
    basis: EvidenceBasis
    evidence: Sequence[Evidence]
    provenance: ExtractionProvenance
    confidence: Decimal | None = None
    schema_review: SchemaReviewEvidence | None = None

    def __post_init__(self) -> None:
        """Keep scoped evidence and bounded, optional confidence."""
        RuntimeTypeValidation.require_exact(
            value=self.id, expected=ProposalId, field="Proposal identity"
        )
        RuntimeTypeValidation.require_exact(
            value=self.scope, expected=ModelScope, field="Proposal scope"
        )
        RuntimeTypeValidation.require_exact(
            value=self.basis, expected=EvidenceBasis, field="Proposal basis"
        )
        RuntimeTypeValidation.require_exact(
            value=self.provenance, expected=ExtractionProvenance, field="Provenance"
        )
        items = SequenceValidation.snapshot_sequence(
            items=self.evidence, item_type=Evidence, field="Evidence"
        )
        if (
            not items
            or self.definition.scope != self.scope
            or self.definition.evidence != items
            or self.definition.basis is not self.basis
        ):
            raise ValueError("Keep the proposal scoped to its definition and cited evidence")

        if self.confidence is not None:
            RuntimeTypeValidation.require_exact(
                value=self.confidence, expected=Decimal, field="Confidence"
            )
            if not self.confidence.is_finite() or not 0 <= self.confidence <= 1:
                raise ValueError("Use confidence between zero and one")

        object.__setattr__(self, "evidence", items)
