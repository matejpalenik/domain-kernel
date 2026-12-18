"""Close all typed model references before constructing any authoritative identity."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.discovery.application.policies.proposal_context_policy import (
    ProposalContextPolicy,
)
from domain_kernel.discovery.application.policies.proposal_member_policy import ProposalMemberPolicy
from domain_kernel.discovery.domain.errors.proposal_validation_error import ProposalValidationError
from domain_kernel.discovery.domain.value_objects.proposal_scope import ProposalScope
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.reference_packs.domain.identifiers.reference_definition_id import (
    ReferenceDefinitionId,
)
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.enums.collection_kind import CollectionKind
from domain_kernel.shared.domain.enums.data_type import DataType
from domain_kernel.shared.domain.enums.value_set_membership import ValueSetMembership
from domain_kernel.shared.domain.policies.shape_graph_validation_policy import (
    ShapeGraphValidationPolicy,
)
from domain_kernel.shared.domain.value_objects.attribution_selector import digest
from domain_kernel.shared.domain.value_objects.business_decision_definition import (
    BusinessDecisionDefinition,
)
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.ontology_module_definition import (
    OntologyModuleDefinition,
)
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.domain.value_objects.process_definition import ProcessDefinition
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition
from domain_kernel.shared.domain.value_objects.rule_definition import RuleDefinition
from domain_kernel.shared.domain.value_objects.scalar_value_type import ScalarValueType
from domain_kernel.shared.domain.value_objects.value_set_definition import ValueSetDefinition
from domain_kernel.shared.domain.value_objects.value_set_type import ValueSetType

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.discovery_context import DiscoveryContext
    from domain_kernel.discovery.domain.value_objects.proposal_batch import ProposalBatch
    from domain_kernel.discovery.domain.value_objects.proposal_member import ProposalMember
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody
    from domain_kernel.shared.domain.types.definition_reference import DefinitionReference
    from domain_kernel.shared.domain.value_objects.cardinality_rule import CardinalityRule
    from domain_kernel.shared.identifiers.content_hash import ContentHash


class ProposalGraphPolicy:
    """Apply the shared model graph rules plus proposal-specific pin and trigger checks."""

    @staticmethod
    def validate(
        *, scope: ProposalScope, batch: ProposalBatch
    ) -> tuple[tuple[ProposalMember, ...], ContentHash]:
        """Reserve the entire keyed inventory before following edges in any proposal."""
        context = ProposalContextPolicy.project(scope=scope)
        local = {
            ProposalScope.local(manifest=scope.manifest, key=p.key): p.content.body
            for p in batch.proposals
        }
        members = ProposalMemberPolicy.inventory(bodies=local)
        bodies: dict[DefinitionReference, DefinitionBody] = {
            item.reference: item.content.body for item in context.definitions
        }
        bodies.update(local.items())
        issues = ShapeGraphValidationPolicy.validate_body_graph(
            bodies=bodies,
            ontologies=context.ontologies,
            permitted_pack=frozenset(
                ref for ref in bodies if isinstance(ref, ReferenceDefinitionId)
            ),
        )
        if issues:
            issue = issues[0]
            positions = {owner.value: i for i, owner in enumerate(local)}
            index = positions.get(str(issue.path[1]), 0) if len(issue.path) > 1 else 0
            raise ProposalValidationError(
                issue=Issue(
                    code=issue.code,
                    path=("proposals", index, "content", "body", *issue.path[2:]),
                    message=issue.message,
                )
            )
        for index, body in enumerate(local.values()):
            ProposalGraphPolicy._check(body=body, index=index, context=context, bodies=bodies)
        normalized = tuple(
            (key, ProposalMemberPolicy.normalized(body=local[key]))
            for key in sorted(local, key=lambda item: item.value)
        )
        return members, digest((scope.manifest.invocation_id, context.reference_pack, normalized))

    @staticmethod
    def _check(
        *,
        index: int,
        body: DefinitionBody,
        context: DiscoveryContext,
        bodies: dict[DefinitionReference, DefinitionBody],
    ) -> None:
        """Check vocabulary pins and the trigger references outside the common edge visitor."""
        path = ("proposals", index, "content", "body")
        if isinstance(body, ProcessDefinition):
            ProposalGraphPolicy._guards(index=index, process=body, bodies=bodies)
        if isinstance(body, OntologyModuleDefinition) and body.ontology not in context.ontologies:
            raise ProposalValidationError(
                issue=Issue(
                    code="unapproved_closure",
                    path=(*path, "ontology"),
                    message="Use an exact host-selected verified closure.",
                )
            )
        if (
            isinstance(body, RelationshipDefinition)
            and body.relation_type is not None
            and body.relation_type not in context.relation_types
        ):
            raise ProposalValidationError(
                issue=Issue(
                    code="unapproved_relation_type",
                    path=(*path, "relation_type"),
                    message="Use an approved directed vocabulary and version.",
                )
            )
        if (
            isinstance(body, RuleDefinition)
            and body.cardinality is not None
            and not ProposalGraphPolicy._valid_rule(rule=body.cardinality, bodies=bodies)
        ):
            raise ProposalValidationError(
                issue=Issue(
                    code="invalid_rule_binding",
                    path=(*path, "cardinality"),
                    message="Check the relationship source, focus field, type and allowed codes.",
                )
            )

    @staticmethod
    def _guards(
        *, index: int, process: ProcessDefinition, bodies: dict[DefinitionReference, DefinitionBody]
    ) -> None:
        """Share a symbolic guard only with a referenced decision declaring that condition."""
        decisions = {a.decision_id for a in process.activities if a.decision_id is not None}
        bindings = [
            condition
            for ref in decisions
            if isinstance(table := bodies[ref], BusinessDecisionDefinition)
            for condition in table.conditions
        ]
        for position, guard in enumerate(process.conditions):
            if guard.input_ids and bindings.count(guard) != 1:
                raise ProposalValidationError(
                    issue=Issue(
                        code="unbound_condition",
                        path=(
                            "proposals",
                            index,
                            "content",
                            "body",
                            "conditions",
                            position,
                            "input_ids",
                        ),
                        message="Bind symbolic inputs to one exact referenced decision condition.",
                    )
                )

    @staticmethod
    def _valid_rule(
        *, rule: CardinalityRule, bodies: dict[DefinitionReference, DefinitionBody]
    ) -> bool:
        """Bind a count rule to its directed source and compatible single scalar field."""
        relation = bodies[rule.relationship]
        focus = bodies[rule.focus]
        if not isinstance(relation, RelationshipDefinition) or not isinstance(
            focus, ConceptDefinition
        ):
            return False
        source = relation.source_concept_id
        if (
            isinstance(rule.relationship, PinnedDefinitionReference)
            and isinstance(rule.focus, PinnedDefinitionReference)
            and source == rule.focus.definition_id
            and rule.relationship.model == rule.focus.model
        ):
            source = rule.focus
        if source != rule.focus:
            return False
        when = rule.when
        if when is None:
            return True
        field = next((a for a in focus.attributes if a.id == when.attribute), None)
        if field is None or field.collection is not CollectionKind.SINGLE:
            return False
        if isinstance(field.value_type, ValueSetType):
            return type(when.value) is str and ProposalGraphPolicy._valid_code(
                owner=rule.focus, target=field.value_type.value_set, code=when.value, bodies=bodies
            )
        kinds = {DataType.INTEGER: int, DataType.BOOLEAN: bool, DataType.STRING: str}
        return isinstance(field.value_type, ScalarValueType) and type(when.value) is kinds.get(
            field.value_type.data_type
        )

    @staticmethod
    def _valid_code(
        *,
        owner: DefinitionReference,
        target: DefinitionReference,
        code: str,
        bodies: dict[DefinitionReference, DefinitionBody],
    ) -> bool:
        """Resolve a dependency's local vocabulary in its own exact model version."""
        if isinstance(owner, PinnedDefinitionReference) and isinstance(target, DefinitionId):
            vocabulary = next(
                (
                    body
                    for pin, body in bodies.items()
                    if isinstance(pin, PinnedDefinitionReference)
                    and pin.model == owner.model
                    and pin.definition_id == target
                ),
                None,
            )
        else:
            vocabulary = bodies.get(target)
        return isinstance(vocabulary, ValueSetDefinition) and (
            vocabulary.membership is ValueSetMembership.OPEN
            or any(member.code.value == code for member in vocabulary.members)
        )
