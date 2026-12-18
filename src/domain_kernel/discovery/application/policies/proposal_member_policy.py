"""Index existing generated identities and natural keys by owner and semantic role."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, assert_never

from domain_kernel.discovery.domain.errors.proposal_validation_error import ProposalValidationError
from domain_kernel.discovery.domain.value_objects.proposal_member import ProposalMember
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.value_objects.acceptance_check_definition import (
    AcceptanceCheckDefinition,
)
from domain_kernel.shared.domain.value_objects.attribution_selector import (
    AttributionPart,
    normalized_body,
)
from domain_kernel.shared.domain.value_objects.business_decision_definition import (
    BusinessDecisionDefinition,
)
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.ontology_module_definition import (
    OntologyModuleDefinition,
)
from domain_kernel.shared.domain.value_objects.process_definition import ProcessDefinition
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition
from domain_kernel.shared.domain.value_objects.rule_definition import RuleDefinition
from domain_kernel.shared.domain.value_objects.semantic_link_definition import (
    SemanticLinkDefinition,
)
from domain_kernel.shared.domain.value_objects.structured_value_definition import (
    StructuredValueDefinition,
)
from domain_kernel.shared.domain.value_objects.unit_definition import UnitDefinition
from domain_kernel.shared.domain.value_objects.value_set_definition import ValueSetDefinition

if TYPE_CHECKING:
    from collections.abc import Iterator

    from domain_kernel.modeling.domain.identifiers.attribute_id import AttributeId
    from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody


class ProposalMemberPolicy:
    """Keep local member symbols separate from global and persistent identifiers."""

    @staticmethod
    def inventory(*, bodies: dict[DefinitionId, DefinitionBody]) -> tuple[ProposalMember, ...]:
        """Reserve all children before validating any edges."""
        identities: set[ProposalMember] = set()
        for index, (owner, body) in enumerate(bodies.items()):
            for part, key, attribute in ProposalMemberPolicy._positions(body=body):
                child = ProposalMember(owner=owner, part=part, key=key, attribute_id=attribute)
                if child in identities:
                    raise ProposalValidationError(
                        issue=Issue(
                            code="duplicate_member",
                            path=("proposals", index, "content", "body", part.value),
                            message="Declare each member once within its owner and role.",
                        )
                    )
                identities.add(child)
        return tuple(
            sorted(
                identities,
                key=lambda m: (
                    m.owner.value,
                    m.part.value,
                    m.key,
                    m.attribute_id.value if m.attribute_id else "",
                ),
            )
        )

    @staticmethod
    def _positions(
        *, body: DefinitionBody
    ) -> Iterator[tuple[AttributionPart, str, AttributeId | None]]:
        """Enumerate exactly the member and bound roles available to attribution."""
        match body:
            case ConceptDefinition() | StructuredValueDefinition():
                yield from ProposalMemberPolicy._fields(body=body)
            case RuleDefinition():
                for constraint in body.constraints:
                    yield AttributionPart.CONSTRAINT, constraint.id, None
            case ValueSetDefinition():
                for member in body.members:
                    yield AttributionPart.MEMBER, member.code.value, None
            case BusinessDecisionDefinition() | ProcessDefinition():
                yield from ProposalMemberPolicy._workflow(body=body)
            case RelationshipDefinition():
                yield AttributionPart.OUTGOING, "minimum", None
                yield AttributionPart.OUTGOING, "maximum", None
                yield AttributionPart.INCOMING, "minimum", None
                yield AttributionPart.INCOMING, "maximum", None

            case (
                UnitDefinition()
                | AcceptanceCheckDefinition()
                | SemanticLinkDefinition()
                | OntologyModuleDefinition()
            ):
                return
            case _:
                assert_never(body)

    @staticmethod
    def _fields(
        *, body: ConceptDefinition | StructuredValueDefinition
    ) -> Iterator[tuple[AttributionPart, str, AttributeId | None]]:
        """Keep constraint identities under the correct attribute."""
        for field in body.attributes:
            yield AttributionPart.ATTRIBUTE, field.id.value, None
            for constraint in field.constraints:
                yield AttributionPart.CONSTRAINT, constraint.id, field.id
        if isinstance(body, ConceptDefinition):
            for key in body.keys:
                yield AttributionPart.KEY, key.id.value, None

    @staticmethod
    def _workflow(
        *, body: BusinessDecisionDefinition | ProcessDefinition
    ) -> Iterator[tuple[AttributionPart, str, AttributeId | None]]:
        """Index all control nodes, parameters, conditions and ordered rows."""
        if isinstance(body, BusinessDecisionDefinition):
            for parameter in body.inputs:
                yield AttributionPart.INPUT, parameter.id, None
            for output in body.outputs:
                yield AttributionPart.OUTPUT, output.id, None
            for row in body.rules:
                yield AttributionPart.RULE, row.id, None
            for condition in body.conditions:
                yield AttributionPart.CONDITION, condition.id.value, None
        else:
            for part, items in (
                (AttributionPart.ROLE, body.roles),
                (AttributionPart.ACTIVITY, body.activities),
                (AttributionPart.EVENT, body.events),
                (AttributionPart.GATEWAY, body.gateways),
                (AttributionPart.FLOW, body.flows),
                (AttributionPart.CONDITION, body.conditions),
            ):
                for item in items:
                    yield part, item.id.value, None

    @staticmethod
    def normalized(*, body: DefinitionBody) -> DefinitionBody:
        """Canonicalize unordered declarations without modifying the submitted batch."""
        if isinstance(body, ProcessDefinition):
            return replace(
                body,
                activities=sorted(body.activities, key=lambda part: part.id.value),
                roles=sorted(body.roles, key=lambda part: part.id.value),
                events=sorted(body.events, key=lambda part: part.id.value),
                gateways=sorted(body.gateways, key=lambda part: part.id.value),
                flows=sorted(body.flows, key=lambda part: part.id.value),
                conditions=sorted(body.conditions, key=lambda part: part.id.value),
            )
        if isinstance(body, BusinessDecisionDefinition):
            return normalized_body(
                replace(
                    body,
                    inputs=sorted(body.inputs, key=lambda item: item.id),
                    outputs=sorted(body.outputs, key=lambda item: item.id),
                    conditions=sorted(body.conditions, key=lambda item: item.id.value),
                )
            )
        if isinstance(body, ConceptDefinition):
            return replace(
                body,
                attributes=sorted(body.attributes, key=lambda item: item.id.value),
                keys=sorted(body.keys, key=lambda item: item.id.value),
            )
        if isinstance(body, StructuredValueDefinition):
            return replace(body, attributes=sorted(body.attributes, key=lambda item: item.id.value))
        return body
