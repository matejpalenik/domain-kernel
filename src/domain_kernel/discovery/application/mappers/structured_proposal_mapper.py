"""Map validated provider rows and bindings to discovery proposals."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, final
from uuid import uuid4

from domain_kernel.discovery.application.policies.evidence.quoted_input_policy import (
    QuotedInputPolicy,
)
from domain_kernel.discovery.domain.snapshots.proposal import Proposal
from domain_kernel.discovery.domain.value_objects.binding_witness import BindingWitness
from domain_kernel.discovery.domain.value_objects.held_relationship import HeldRelationship
from domain_kernel.discovery.domain.value_objects.relationship_binding import RelationshipBinding
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.review.domain.identifiers.proposal_id import ProposalId
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.domain.enums.evidence_basis import EvidenceBasis
from domain_kernel.shared.domain.value_objects.cardinality_bounds import CardinalityBounds
from domain_kernel.shared.domain.value_objects.relationship_cardinality import (
    RelationshipCardinality,
)
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.discovery.application.requests.bound_proposal_input import (
        BoundProposalInput,
    )
    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.schemas.endpoints.binding_envelope import (
        BindingEnvelope,
    )
    from domain_kernel.discovery.application.schemas.held.held_claim import HeldClaim
    from domain_kernel.discovery.application.schemas.output.draft_fields import _DraftFields
    from domain_kernel.discovery.application.schemas.output.response import _Response
    from domain_kernel.discovery.domain.value_objects.extraction_provenance import (
        ExtractionProvenance,
    )
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.sources.domain.models import Evidence


@final
class StructuredProposalMapper:
    """Map validated provider rows and bindings to discovery proposals."""

    @staticmethod
    def from_row(  # noqa: PLR0913 - Construct one proposal and its captured identity.
        *,
        row: _DraftFields,
        body: DefinitionBody,
        scope: ModelScope,
        corpus: Sequence[Evidence],
        provenance: ExtractionProvenance,
        identifier: DefinitionId | None = None,
    ) -> Proposal:
        """Build a typed proposal with its bound evidence and provenance."""
        evidence = tuple(corpus[index - 1] for index in row.citations)
        basis = EvidenceBasis.HYPOTHESIS
        return Proposal(
            id=ProposalId(value=uuid4().hex),
            scope=scope,
            definition=Definition(
                id=identifier or DefinitionId(value=uuid4().hex),
                revision=1,
                scope=scope,
                name=row.name,
                display_name=row.display_name,
                meaning=row.meaning,
                body=body,
                basis=basis,
                evidence=evidence,
            ),
            basis=basis,
            evidence=evidence,
            confidence=None if row.confidence is None else Decimal(row.confidence),
            provenance=provenance,
        )

    @staticmethod
    def held_relationship(*, item: HeldClaim, inputs: Sequence[InferenceInput]) -> HeldRelationship:
        """Decode one unresolved relationship and retain its exact source anchors."""
        claim = item.claim
        if claim.kind != "relationship" or not claim.source or not claim.target:
            raise ValueError("Hold an ordered relationship claim.")

        witnesses: list[BindingWitness] = []
        for qualifier in (claim, *claim.conditions, *claim.exceptions):
            for anchor in qualifier.evidence:
                passage = QuotedInputPolicy.resolve(inputs=inputs, anchor=anchor)
                witnesses.append(BindingWitness(evidence=passage.evidence[0], quote=anchor.quote))

        return HeldRelationship(
            claim_id=claim.claim_id,
            predicate=claim.name,
            source=claim.source,
            target=claim.target,
            meaning=claim.meaning,
            reason=item.reason,
            evidence=tuple(dict.fromkeys(witnesses)),
            conditions=tuple(q.text for q in claim.conditions),
            exceptions=tuple(q.text for q in claim.exceptions),
            dependency_ids=tuple(DefinitionId(value=identity) for identity in item.dependency_ids),
        )

    @staticmethod
    def bound_relationships(
        *,
        result: _Response,
        envelope: BindingEnvelope,
        request: BoundProposalInput,
        concepts: dict[str, Definition],
        corpus: Sequence[Evidence],
    ) -> tuple[tuple[Proposal, ...], tuple[RelationshipBinding, ...]]:
        """Materialize relationships using the verified endpoint binding envelope."""
        proposals: list[Proposal] = []
        bindings: list[RelationshipBinding] = []
        rows = {item.name: item for item in result.relationships}
        cardinality = RelationshipCardinality(
            outgoing=CardinalityBounds(maximum=None), incoming=CardinalityBounds(maximum=None)
        )
        for edge in envelope.edges:
            source = request.endpoint(reference=edge.source, concepts=concepts)
            target = request.endpoint(reference=edge.target, concepts=concepts)
            identifier = None
            if edge.proposal_name is not None:
                row = rows.pop(edge.proposal_name)
                if (
                    source is None
                    or target is None
                    or source.definition_id is None
                    or target.definition_id is None
                ):
                    raise ValueError("Resolve both endpoints before proposing an edge.")

                identifier = request.identity(key=edge.claim_id, kind="relationship")
                proposals.append(
                    StructuredProposalMapper.from_row(
                        row=row,
                        scope=request.context.scope,
                        corpus=corpus,
                        provenance=request.provenance,
                        identifier=identifier,
                        body=RelationshipDefinition(
                            source_concept_id=source.definition_id,
                            target_concept_id=target.definition_id,
                            cardinality=cardinality,
                        ),
                    )
                )

            bindings.append(
                RelationshipBinding(
                    claim_id=edge.claim_id,
                    relationship_id=identifier,
                    source=source,
                    target=target,
                    evidence=request.witnesses(anchors=edge.evidence),
                    identity_evidence=request.witnesses(anchors=edge.identity_evidence),
                    origin_claim_ids=tuple(edge.origin_claim_ids),
                    reason=edge.reason,
                    previous_source=request.endpoint(
                        reference=edge.previous_source, concepts=concepts
                    ),
                    previous_target=request.endpoint(
                        reference=edge.previous_target, concepts=concepts
                    ),
                )
            )

        if rows:
            raise ValueError("Bind every staged relationship.")

        return tuple(proposals), tuple(bindings)
