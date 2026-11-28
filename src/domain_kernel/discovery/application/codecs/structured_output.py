"""The closed structured discovery response and its conversion to typed drafts."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING

from pydantic import ValidationError

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.mappers.structured_proposal_mapper import (
    StructuredProposalMapper,
)
from domain_kernel.discovery.application.policies.endpoints.endpoint_contract_policy import (
    REPAIR_VERSION,
    EndpointContractPolicy,
)
from domain_kernel.discovery.application.schemas.endpoints.binding_envelope import BindingEnvelope
from domain_kernel.discovery.application.schemas.held.held_claims import HeldClaims
from domain_kernel.discovery.application.schemas.output.relation_fields import _RelationFields
from domain_kernel.discovery.application.schemas.output.response import _Response
from domain_kernel.modeling.domain.enums.definition_kind import DefinitionKind
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.value_objects.cardinality_bounds import CardinalityBounds
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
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
    from domain_kernel.discovery.application.schemas.output.draft_fields import _DraftFields
    from domain_kernel.discovery.domain.snapshots.proposal import Proposal
    from domain_kernel.discovery.domain.value_objects.extraction_provenance import (
        ExtractionProvenance,
    )
    from domain_kernel.discovery.domain.value_objects.held_relationship import HeldRelationship
    from domain_kernel.discovery.domain.value_objects.interpretation_context import (
        InterpretationContext,
    )
    from domain_kernel.discovery.domain.value_objects.relationship_binding import (
        RelationshipBinding,
    )
    from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
    from domain_kernel.sources.domain.models import Evidence


class StructuredOutput:
    """Validate provider proposals and bind them to exact evidence."""

    @staticmethod
    def response_schema() -> str:
        """Encode the fixed object and response field contract."""
        return CanonicalJson.encode(value=_Response.model_json_schema()).decode()

    @staticmethod
    def output_error(*, code: str, path: tuple[str | int, ...], message: str) -> InferenceError:
        """Identify a field without echoing untrusted provider content."""
        location = ".".join(map(str, path)) or "response"
        detail = f"Review provider output at {location}. {message}"
        return InferenceError(message=detail, issue=Issue(code=code, path=path, message=detail))

    @staticmethod
    def _shape_error(*, error: ValidationError) -> InferenceError:
        """Translate invalid provider fields into a sanitized issue."""
        item = error.errors(include_input=False, include_context=False, include_url=False)[0]
        fields = {*_Response.model_fields, *_RelationFields.model_fields}
        path = tuple(i if isinstance(i, int) or i in fields else "<field>" for i in item["loc"])

        return StructuredOutput.output_error(
            code="invalid_shape", path=path, message=f"Schema check: {item['type']}."
        )

    @staticmethod
    def _check_fields(
        *, result: _Response, limit: int | None, citations: int, available: set[str]
    ) -> None:
        """Validate the provider claim before materializing its domain fields."""
        if limit is not None and len(result.concepts) + len(result.relationships) > limit:
            raise StructuredOutput.output_error(
                code="proposal_limit", path=(), message="Reduce the batch size."
            )

        seen: set[str] = set()
        for group, rows in (("concepts", result.concepts), ("relationships", result.relationships)):
            for index, row in enumerate(rows):
                path = (group, index)
                if row.name in seen:
                    raise StructuredOutput.output_error(
                        code="duplicate_name",
                        path=(*path, "name"),
                        message="Use a unique proposal name.",
                    )

                seen.add(row.name)
                StructuredOutput._check_row(
                    row=row, path=path, citations=citations, available=available
                )

    @staticmethod
    def _check_row(
        *, row: _DraftFields, path: tuple[str, int], citations: int, available: set[str]
    ) -> None:
        """Check proposal names, citations, and typed source references."""
        for field, value in (("meaning", row.meaning), ("display_name", row.display_name)):
            if not value.strip():
                raise StructuredOutput.output_error(
                    code="empty_text", path=(*path, field), message="Supply nonblank text."
                )

        for pos, citation in enumerate(row.citations):
            if citation > citations or citation in row.citations[:pos]:
                raise StructuredOutput.output_error(
                    code="invalid_citation",
                    path=(*path, "citations", pos),
                    message="Use a distinct index from the supplied passages.",
                )

        StructuredOutput._check_confidence(value=row.confidence, path=path)
        if isinstance(row, _RelationFields):
            for field, endpoint in (("source", row.source), ("target", row.target)):
                if endpoint not in available:
                    raise StructuredOutput.output_error(
                        code="unknown_endpoint",
                        path=(*path, field),
                        message="Use the name of an approved or proposed concept.",
                    )

    @staticmethod
    def _check_confidence(*, value: str | None, path: tuple[str, int]) -> None:
        """Accept only a finite confidence within the declared interval."""
        if value is not None:
            try:
                confidence = Decimal(value)
            except InvalidOperation:
                confidence = Decimal("NaN")

            if not confidence.is_finite() or not 0 <= confidence <= 1:
                raise StructuredOutput.output_error(
                    code="invalid_confidence",
                    path=(*path, "confidence"),
                    message="Supply null or a decimal between zero and one.",
                )

    @staticmethod
    def decode_proposals(
        *,
        output: str,
        context: InterpretationContext,
        corpus: Sequence[Evidence],
        provenance: ExtractionProvenance,
        max_proposals: int | None,
    ) -> tuple[Proposal, ...]:
        """Validate the entire provider response before exposing any typed proposal."""
        try:
            result = _Response.model_validate_json(output)
        except ValidationError as error:
            raise StructuredOutput._shape_error(error=error) from None

        StructuredOutput._check_fields(
            result=result,
            limit=max_proposals,
            citations=len(corpus),
            available={
                item.name
                for item in context.approved_definitions
                if item.kind is DefinitionKind.CONCEPT
            }
            | {item.name for item in result.concepts},
        )

        try:
            proposals = [
                StructuredProposalMapper.from_row(
                    row=row,
                    body=ConceptDefinition(),
                    scope=context.scope,
                    corpus=corpus,
                    provenance=provenance,
                )
                for row in result.concepts
            ]
            available = {
                item.name: item.id
                for item in context.approved_definitions
                if item.kind is DefinitionKind.CONCEPT
            }
            available.update({item.definition.name: item.definition.id for item in proposals})
            cardinality = RelationshipCardinality(
                outgoing=CardinalityBounds(maximum=None),
                incoming=CardinalityBounds(maximum=None),
            )
            for relation in result.relationships:
                body = RelationshipDefinition(
                    source_concept_id=available[relation.source],
                    target_concept_id=available[relation.target],
                    cardinality=cardinality,
                )
                proposals.append(
                    StructuredProposalMapper.from_row(
                        row=relation,
                        body=body,
                        scope=context.scope,
                        corpus=corpus,
                        provenance=provenance,
                    )
                )
        except (ValidationError, TypeError, ValueError, KeyError, InvalidOperation):
            raise InferenceError(
                message="Review provider output for complete typed proposals and exact citations.",
            ) from None

        return tuple(proposals)

    @staticmethod
    def decode_held_relationships(
        *, content: str, inputs: Sequence[InferenceInput], proposals: Sequence[Proposal]
    ) -> tuple[tuple[HeldRelationship, ...], dict[DefinitionId, HeldRelationship]]:
        """Resolve held evidence and link provisional holds to their typed relationship IDs."""
        by_name = {
            p.definition.name: p.definition.id
            for p in proposals
            if isinstance(p.definition.body, RelationshipDefinition)
        }
        held: list[HeldRelationship] = []
        provisional: dict[DefinitionId, HeldRelationship] = {}

        try:
            for item in HeldClaims.model_validate_json(content).held:
                claim = StructuredProposalMapper.held_relationship(item=item, inputs=inputs)
                if item.proposal_name is None:
                    held.append(claim)
                    continue

                identifier = by_name[item.proposal_name]
                if identifier in provisional:
                    raise InferenceError(
                        message="Use one conditional hold per relationship proposal."
                    )

                provisional[identifier] = claim
        except (ValidationError, TypeError, ValueError, KeyError):
            raise InferenceError(
                message="Use exact source evidence for held relationships."
            ) from None

        return tuple(held), provisional

    @staticmethod
    def decode_bound_proposals(
        *, output: str, binding_json: str, request: BoundProposalInput
    ) -> tuple[tuple[Proposal, ...], tuple[RelationshipBinding, ...]]:
        """Validate the staged adapter's handoff without resolving edges through display names."""
        try:
            result = _Response.model_validate_json(output)
            envelope = BindingEnvelope.model_validate_json(binding_json)
            approved = {
                item.name: item
                for item in request.context.approved_definitions
                if item.kind is DefinitionKind.CONCEPT
            }
            corpus = tuple(item.evidence[0] for item in request.inputs)
            names = {item.name for item in result.concepts}
            StructuredOutput._check_fields(
                result=result,
                limit=request.max_proposals,
                citations=len(corpus),
                available=names | approved.keys(),
            )
            StructuredOutput._check_concept_projection(
                names=names, envelope=envelope, approved=set(approved)
            )
            concepts = {
                EndpointContractPolicy.approved_key(
                    identity=item.id.value, revision=item.revision
                ): item
                for item in approved.values()
            }
            rows = {item.name: item for item in result.concepts}
            proposals: list[Proposal] = []
            for key, name in envelope.concepts.items():
                proposal = StructuredProposalMapper.from_row(
                    row=rows[name],
                    body=ConceptDefinition(),
                    scope=request.context.scope,
                    corpus=corpus,
                    provenance=request.provenance,
                    identifier=request.identity(key=key, kind="concept"),
                )
                concepts[key] = proposal.definition
                proposals.append(proposal)

            edges = StructuredProposalMapper.bound_relationships(
                result=result,
                envelope=envelope,
                request=request,
                concepts=concepts,
                corpus=corpus,
            )
        except (ValidationError, TypeError, ValueError, KeyError, InvalidOperation):
            raise StructuredOutput.output_error(
                code="invalid_endpoint_binding",
                path=("relationships",),
                message="Use exact issued endpoint bindings and source evidence.",
            ) from None

        return (*proposals, *edges[0]), edges[1]

    @staticmethod
    def _check_concept_projection(
        *, names: set[str], envelope: BindingEnvelope, approved: set[str]
    ) -> None:
        """Verify that all projected concepts correspond to admitted bound claims."""
        if (
            len(names) != len(envelope.concepts)
            or names != set(envelope.concepts.values())
            or names.intersection(approved)
            or any(
                not key.startswith("entity-" if envelope.contract == REPAIR_VERSION else "m-")
                for key in envelope.concepts
            )
        ):
            raise ValueError("Bind each staged concept to one proposal.")
