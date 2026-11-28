"""Map admitted provider schemas and captured evidence to proposals."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, final
from uuid import NAMESPACE_URL, uuid5

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.domain.identifiers.question_id import QuestionId
from domain_kernel.discovery.domain.snapshots.proposal import Proposal
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.review.domain.identifiers.proposal_id import ProposalId
from domain_kernel.review.domain.questions import Question
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.domain.enums.evidence_basis import EvidenceBasis
from domain_kernel.shared.domain.value_objects.cardinality_bounds import CardinalityBounds
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.relationship_cardinality import (
    RelationshipCardinality,
)
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.schemas.model.candidate_schema import CandidateSchema
    from domain_kernel.discovery.application.schemas.model.clarification import Clarification
    from domain_kernel.discovery.application.schemas.model.concept import Concept
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody
    from domain_kernel.sources.domain.models import Evidence


@final
class SchemaProposalMapper:
    """Map admitted provider schemas and captured evidence to proposals."""

    @staticmethod
    def from_schema(
        *,
        draft: DiscoveryDraft,
        candidate: CandidateSchema,
        inputs: Sequence[InferenceInput],
    ) -> DiscoveryDraft:
        """Materialize admitted meanings with exact citations and resolved type endpoints."""
        endpoints = {
            item.name: item.id
            for item in draft.context.approved_definitions
            if isinstance(item.body, ConceptDefinition)
        }
        proposals: list[Proposal] = []
        for row in candidate.concepts:
            if row.name in endpoints:
                raise InferenceError(
                    message="Reuse an approved concept through its exact endpoint."
                )

            item = SchemaProposalMapper._proposal(
                row=row, body=ConceptDefinition(), draft=draft, inputs=inputs
            )
            proposals.append(item)
            endpoints[row.name] = item.definition.id

        unbounded = CardinalityBounds(maximum=None)
        for row in candidate.relationships:
            if row.source not in endpoints or row.target not in endpoints:
                raise InferenceError(
                    message="Admit both reusable endpoints before their relationship."
                )

            body = RelationshipDefinition(
                source_concept_id=endpoints[row.source],
                target_concept_id=endpoints[row.target],
                cardinality=RelationshipCardinality(outgoing=unbounded, incoming=unbounded),
            )
            proposals.append(
                SchemaProposalMapper._proposal(row=row, body=body, draft=draft, inputs=inputs)
            )

        return replace(
            draft,
            schema_modeled=True,
            proposals=tuple(proposals),
            schema_questions=tuple(
                Question(
                    id=QuestionId(
                        value=SchemaProposalMapper._identity(
                            draft=draft, name=text, kind="question"
                        )
                    ),
                    text=text,
                    required=False,
                    scope_text=draft.context.model_description,
                    obligation_id=None,
                    evidence=SchemaProposalMapper._citations(inputs=inputs, indexes=indexes),
                )
                for text, indexes in SchemaProposalMapper._group_questions(
                    questions=candidate.questions
                ).items()
            ),
        )

    @staticmethod
    def _identity(*, draft: DiscoveryDraft, name: str, kind: str) -> str:
        """Derive a deterministic identity within the draft's run and record kind."""
        return uuid5(NAMESPACE_URL, f"domain-kernel/{draft.run_id.value}/{kind}/{name}").hex

    @staticmethod
    def _citations(
        *, inputs: Sequence[InferenceInput], indexes: Sequence[int]
    ) -> tuple[Evidence, ...]:
        """Collect each exact citation once in its original passage order."""
        return tuple(
            dict.fromkeys(item for index in indexes for item in inputs[index - 1].evidence)
        )

    @staticmethod
    def _proposal(
        *,
        row: Concept,
        body: DefinitionBody,
        draft: DiscoveryDraft,
        inputs: Sequence[InferenceInput],
    ) -> Proposal:
        """Build a typed hypothesis with its nominal identity and source evidence."""
        evidence = SchemaProposalMapper._citations(inputs=inputs, indexes=row.citations)
        return Proposal(
            id=ProposalId(
                value=SchemaProposalMapper._identity(draft=draft, name=row.name, kind="proposal")
            ),
            scope=draft.scope,
            definition=Definition(
                id=DefinitionId(
                    value=SchemaProposalMapper._identity(
                        draft=draft, name=row.name, kind="definition"
                    )
                ),
                revision=1,
                scope=draft.scope,
                name=row.name,
                display_name=row.display_name,
                meaning=row.meaning,
                body=body,
                basis=EvidenceBasis.HYPOTHESIS,
                evidence=evidence,
            ),
            basis=EvidenceBasis.HYPOTHESIS,
            evidence=evidence,
            provenance=draft.provenance,
        )

    @staticmethod
    def _group_questions(*, questions: Sequence[Clarification]) -> dict[str, list[int]]:
        """Group distinct question references by the admitted definition."""
        grouped: dict[str, list[int]] = {}
        for item in questions:
            grouped.setdefault(item.text.strip(), []).extend(item.citations)

        return grouped
