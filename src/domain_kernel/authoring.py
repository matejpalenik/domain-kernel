"""Build connected model change plans with an in-memory authoring session."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING, Final, final
from uuid import uuid4

from domain_kernel.modeling.domain.enums.definition_kind import DefinitionKind
from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.modeling.domain.errors.definition_already_exists_error import (
    DefinitionAlreadyExistsError,
)
from domain_kernel.modeling.domain.errors.definition_not_found_error import DefinitionNotFoundError
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.models import ModelInfo
from domain_kernel.review.domain.enums.case_kind import CaseKind
from domain_kernel.review.domain.enums.case_status import CaseStatus
from domain_kernel.review.domain.errors.invalid_decision_error import InvalidDecisionError
from domain_kernel.review.domain.identifiers.change_plan_id import ChangePlanId
from domain_kernel.shared.domain.entities.attribute_definition import AttributeDefinition
from domain_kernel.shared.domain.entities.concept import Concept
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.domain.entities.key_definition import KeyDefinition
from domain_kernel.shared.domain.entities.model_change_plan import ModelChangePlan
from domain_kernel.shared.domain.policies.lookup_naming_policy import LookupNamingPolicy
from domain_kernel.shared.domain.policies.shape_graph_validation_policy import (
    ShapeGraphValidationPolicy,
)
from domain_kernel.shared.domain.value_objects.authored_content import AuthoredContent
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.definition_support import (
    AuthoredOrigin,
    ProposedSupport,
)
from domain_kernel.shared.domain.value_objects.dependency_change_intent import (
    DependencyChangeIntent,
)
from domain_kernel.shared.domain.value_objects.plans.correct_mapping import CorrectMapping
from domain_kernel.shared.domain.value_objects.plans.create_definition import CreateDefinition
from domain_kernel.shared.domain.value_objects.plans.include_case import IncludeCase
from domain_kernel.shared.domain.value_objects.plans.restore_definition import RestoreDefinition
from domain_kernel.shared.domain.value_objects.plans.retire_definition import RetireDefinition
from domain_kernel.shared.domain.value_objects.plans.revise_definition import ReviseDefinition
from domain_kernel.shared.domain.value_objects.process_definition import ProcessDefinition
from domain_kernel.shared.domain.value_objects.quantity_binding import QuantityBinding
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition
from domain_kernel.shared.domain.value_objects.structured_value_definition import (
    StructuredValueDefinition,
)
from domain_kernel.shared.domain.value_objects.terminology import Terminology
from domain_kernel.shared.domain.value_objects.unit_definition import UnitDefinition
from domain_kernel.shared.domain.value_objects.value_set_definition import ValueSetDefinition
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from collections.abc import Generator, Sequence

    from domain_kernel.modeling.domain.identifiers.attribute_id import AttributeId
    from domain_kernel.modeling.domain.identifiers.key_id import KeyId
    from domain_kernel.review.domain.decisions import ContentChangeAction, RejectChanges
    from domain_kernel.review.domain.identifiers.proposal_id import ProposalId
    from domain_kernel.review.domain.models import ReviewCase
    from domain_kernel.shared.domain.entities.activity import Activity
    from domain_kernel.shared.domain.entities.condition import Condition
    from domain_kernel.shared.domain.entities.event import Event
    from domain_kernel.shared.domain.entities.flow import Flow
    from domain_kernel.shared.domain.entities.gateway import Gateway
    from domain_kernel.shared.domain.entities.role import Role
    from domain_kernel.shared.domain.enums.collection_kind import CollectionKind
    from domain_kernel.shared.domain.enums.nullability import Nullability
    from domain_kernel.shared.domain.enums.value_set_membership import ValueSetMembership
    from domain_kernel.shared.domain.types.attribute_type import AttributeType
    from domain_kernel.shared.domain.types.company_definition_reference import (
        CompanyDefinitionReference,
    )
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody
    from domain_kernel.shared.domain.types.definition_reference import DefinitionReference
    from domain_kernel.shared.domain.types.lifecycle_operation import LifecycleOperation
    from domain_kernel.shared.domain.types.mapping_correction_action import MappingCorrectionAction
    from domain_kernel.shared.domain.types.planned_operation import PlannedOperation
    from domain_kernel.shared.domain.value_objects.constraint_definition import ConstraintDefinition
    from domain_kernel.shared.domain.value_objects.count import Count
    from domain_kernel.shared.domain.value_objects.ontology_term_reference import (
        OntologyTermReference,
    )
    from domain_kernel.shared.domain.value_objects.plans.map_to_planned_definition import (
        MapToPlannedDefinition,
    )
    from domain_kernel.shared.domain.value_objects.relationship_cardinality import (
        RelationshipCardinality,
    )
    from domain_kernel.shared.domain.value_objects.value_set_member import ValueSetMember
    from domain_kernel.sources.domain.models import Evidence


_OWNED_ISSUE_PATH_LENGTH = 2


class Unset(Enum):
    """Omission marker for authoring fields that preserve an inspected value."""

    VALUE = "unset"


UNSET: Final = Unset.VALUE


@dataclass(frozen=True, kw_only=True)
class _ConceptChildren:
    original: Concept
    attributes: tuple[AttributeDefinition, ...]
    keys: tuple[KeyDefinition, ...]
    changed_attributes: frozenset[AttributeId] = frozenset()
    changed_keys: frozenset[KeyId] = frozenset()


class DomainModelBuilder:
    """Capture authored definitions and inspected references before submission."""

    def __init__(self, *, model_info: ModelInfo, authorship: AuthoredOrigin | None = None) -> None:
        """Pin the inspected workspace revision without obtaining resources."""
        RuntimeTypeValidation.require_exact(
            value=model_info, expected=ModelInfo, field="Model information"
        )
        self._info: Final = model_info
        self._authorship: Final = (
            ProposedSupport(origin=authorship) if authorship is not None else None
        )
        self._operations: list[PlannedOperation] = []
        self._bindings: dict[DefinitionId, Definition] = {}
        self._last_plan: ModelChangePlan | None = None
        self._dependency_change: DependencyChangeIntent | None = None
        self._local_creations: set[DefinitionId] = set()
        self._local_revisions: set[DefinitionId] = set()
        self._children: dict[DefinitionId, _ConceptChildren] = {}
        self._explicit_bodies: set[DefinitionId] = set()
        self._edited_fields: dict[DefinitionId, frozenset[str]] = {}

        self._inspected_cases: list[ReviewCase] = []
        self._submitting: bool = False
        self._sealed: tuple[str, str, str | None] | None = None

    def _require_mutable(self) -> None:
        if self._sealed is not None or self._submitting:
            raise InvalidDecisionError(message="The draft is sealed or being submitted.")

    def add_definition(  # noqa: PLR0913 - The authoring fields are explicit.
        self,
        *,
        meaning: str,
        body: DefinitionBody,
        display_name: str | None = None,
        name: str | None = None,
        aliases: Sequence[str] = (),
        terminology: Terminology | None = None,
        referenced_definitions: Sequence[Definition] = (),
    ) -> DefinitionId:
        """Author one typed definition and capture its inspected references."""
        self._require_mutable()
        if not SequenceValidation.is_non_string_sequence(value=referenced_definitions):
            raise TypeError("Referenced definitions must be a sequence")
        lookup, label = LookupNamingPolicy.resolve_names(name=name, display_name=display_name)
        captured = DomainModelBuilder._process_bindings(body=body)
        bindings = self._with_bindings(definitions=(*referenced_definitions, *captured))
        names = {
            item.content.name for item in self._operations if isinstance(item, CreateDefinition)
        }
        if lookup in names or lookup in {binding.name for binding in bindings.values()}:
            raise DefinitionAlreadyExistsError
        identity = DefinitionId(value=uuid4().hex)
        operation = CreateDefinition(
            definition_id=identity,
            content=AuthoredContent(
                name=lookup,
                display_name=label,
                meaning=meaning,
                body=body,
                aliases=aliases,
                terminology=Terminology() if terminology is None else terminology,
            ),
            reason="Create definition",
        )
        _ = operation.draft(scope=self._info.scope)
        self._operations.append(operation)
        self._local_creations.add(identity)
        self._bindings = bindings
        return identity

    def _with_bindings(
        self, *, definitions: Sequence[Definition]
    ) -> dict[DefinitionId, Definition]:
        if not SequenceValidation.is_non_string_sequence(value=definitions):
            raise TypeError("Referenced definitions must be a sequence")
        bindings = self._bindings.copy()
        for supplied in definitions:
            bound = DomainModelBuilder._capture(definition=supplied)
            if bound.scope != self._info.scope or bound.status is not DefinitionStatus.APPROVED:
                raise ValueError("Supply approved definitions inspected in this model")
            if bindings.setdefault(bound.id, bound) != bound:
                raise ValueError("Bind only one inspected revision of an existing definition")
        return bindings

    def add_concept(  # noqa: PLR0913 - Keep the concept fields explicit.
        self,
        *,
        meaning: str,
        display_name: str | None = None,
        name: str | None = None,
        attributes: Sequence[AttributeDefinition] = (),
        keys: Sequence[KeyDefinition] = (),
        aliases: Sequence[str] = (),
        terminology: Terminology | None = None,
        referenced_definitions: Sequence[Definition] = (),
    ) -> DefinitionId:
        """Author a concept and its direct business fields and keys."""
        return self.add_definition(
            meaning=meaning,
            display_name=display_name,
            name=name,
            body=ConceptDefinition(attributes=attributes, keys=keys),
            aliases=aliases,
            terminology=terminology,
            referenced_definitions=referenced_definitions,
        )

    def add_process(  # noqa: PLR0913 - Explicit named process parts.
        self,
        *,
        meaning: str,
        activities: Sequence[Activity],
        events: Sequence[Event],
        roles: Sequence[Role],
        flows: Sequence[Flow],
        display_name: str | None = None,
        name: str | None = None,
        gateways: Sequence[Gateway] = (),
        conditions: Sequence[Condition] = (),
        aliases: Sequence[str] = (),
        terminology: Terminology | None = None,
        referenced_definitions: Sequence[Definition] = (),
    ) -> DefinitionId:
        """Author one complete descriptive process and bind its inspected definitions."""
        return self.add_definition(
            body=ProcessDefinition(
                activities=activities,
                events=events,
                roles=roles,
                flows=flows,
                gateways=gateways,
                conditions=conditions,
            ),
            meaning=meaning,
            display_name=display_name,
            name=name,
            aliases=aliases,
            terminology=terminology,
            referenced_definitions=referenced_definitions,
        )

    def add_unit(  # noqa: PLR0913 - The authoring fields are explicit.
        self,
        *,
        meaning: str,
        display_name: str | None = None,
        name: str | None = None,
        symbol: str | None = None,
        ontology_term: OntologyTermReference | None = None,
        aliases: Sequence[str] = (),
        terminology: Terminology | None = None,
    ) -> DefinitionId:
        """Author one reusable unit under the ordinary definition contract."""
        return self.add_definition(
            meaning=meaning,
            display_name=display_name,
            name=name,
            aliases=aliases,
            terminology=terminology,
            body=UnitDefinition(
                symbol=symbol,
                ontology_term=ontology_term,
            ),
        )

    def add_value_set(  # noqa: PLR0913 - The authoring fields are explicit.
        self,
        *,
        meaning: str,
        membership: ValueSetMembership,
        members: Sequence[ValueSetMember],
        display_name: str | None = None,
        name: str | None = None,
        aliases: Sequence[str] = (),
        terminology: Terminology | None = None,
        referenced_definitions: Sequence[Definition] = (),
    ) -> DefinitionId:
        """Author the exact vocabulary and its typed unit edges."""
        return self.add_definition(
            meaning=meaning,
            display_name=display_name,
            name=name,
            aliases=aliases,
            terminology=terminology,
            referenced_definitions=referenced_definitions,
            body=ValueSetDefinition(membership=membership, members=members),
        )

    def add_quantity(  # noqa: PLR0913 - The authoring fields are explicit.
        self,
        *,
        meaning: str,
        units: Definition[ValueSetDefinition] | DefinitionReference,
        quantity_kind: OntologyTermReference | None = None,
        display_name: str | None = None,
        name: str | None = None,
        aliases: Sequence[str] = (),
        terminology: Terminology | None = None,
    ) -> DefinitionId:
        """Author one local quantity using an explicitly bound unit vocabulary."""
        ref, binding = DomainModelBuilder._reference(value=units, kind=DefinitionKind.VALUE_SET)
        magnitude = AttributeDefinition.decimal(display_name="Magnitude", required=True)
        unit = AttributeDefinition.value_set(display_name="Unit", value_set=ref, required=True)
        return self.add_definition(
            meaning=meaning,
            display_name=display_name,
            name=name,
            aliases=aliases,
            terminology=terminology,
            referenced_definitions=binding,
            body=StructuredValueDefinition(
                attributes=(magnitude, unit),
                quantity=QuantityBinding(
                    magnitude=magnitude.id,
                    unit=unit.id,
                    quantity_kind=quantity_kind,
                ),
            ),
        )

    def add_relationship(  # noqa: PLR0913 - The authoring fields are explicit.
        self,
        *,
        meaning: str,
        source: Definition[ConceptDefinition] | CompanyDefinitionReference,
        target: Definition[ConceptDefinition] | CompanyDefinitionReference,
        cardinality: RelationshipCardinality,
        display_name: str | None = None,
        name: str | None = None,
        aliases: Sequence[str] = (),
        terminology: Terminology | None = None,
    ) -> DefinitionId:
        """Author a directed business relationship between exact concept references."""
        from_id, from_binding = DomainModelBuilder._reference(
            value=source, kind=DefinitionKind.CONCEPT
        )
        to_id, to_binding = DomainModelBuilder._reference(value=target, kind=DefinitionKind.CONCEPT)
        return self.add_definition(
            meaning=meaning,
            display_name=display_name,
            name=name,
            aliases=aliases,
            terminology=terminology,
            referenced_definitions=(
                *from_binding,
                *to_binding,
            ),
            body=RelationshipDefinition(
                source_concept_id=from_id,
                target_concept_id=to_id,
                cardinality=cardinality,
            ),
        )

    def edit_definition(  # noqa: PLR0913 - Each field may be preserved independently.
        self,
        *,
        definition: Definition,
        display_name: str | Unset = UNSET,
        meaning: str | Unset = UNSET,
        body: DefinitionBody | Unset = UNSET,
        aliases: Sequence[str] | Unset = UNSET,
        terminology: Terminology | Unset = UNSET,
        referenced_definitions: Sequence[Definition] = (),
    ) -> None:
        """Stage an inspected revision with stable identity and preserved omissions."""
        self._require_mutable()
        before = DomainModelBuilder._capture(definition=definition)
        if before.id in self._children and not isinstance(body, Unset):
            raise ValueError("A whole-body edit conflicts with staged child edits")
        fields = frozenset(
            name
            for name, value in (
                ("display_name", display_name),
                ("meaning", meaning),
                ("body", body),
                ("aliases", aliases),
                ("terminology", terminology),
            )
            if not isinstance(value, Unset)
        )
        previous = self._edited_fields.get(before.id, frozenset())
        if not fields or (previous & fields and not isinstance(self, ModelDraft)):
            raise ValueError("Edit distinct authored fields from the original inspected definition")
        before, creation, current, content = self._editing(before)
        revised = replace(
            content,
            display_name=DomainModelBuilder._selected(
                value=display_name, existing=content.display_name
            ),
            meaning=DomainModelBuilder._selected(value=meaning, existing=content.meaning),
            body=DomainModelBuilder._selected(value=body, existing=content.body),
            aliases=DomainModelBuilder._selected(value=aliases, existing=content.aliases),
            terminology=DomainModelBuilder._selected(
                value=terminology, existing=content.terminology
            ),
        )
        if revised == content:
            raise ValueError("Change the inspected definition before staging an edit")
        if not SequenceValidation.is_non_string_sequence(value=referenced_definitions):
            raise TypeError("Referenced definitions must be a sequence")
        captured = DomainModelBuilder._process_bindings(body=revised.body)
        bindings = self._with_bindings(definitions=(*referenced_definitions, *captured))
        if creation is not None:
            if revised.body.kind != creation.content.body.kind:
                raise ValueError("Keep the staged definition kind.")
            changed = replace(creation, content=revised)
            _ = changed.draft(scope=self._info.scope)
            self._operations[self._operations.index(creation)] = changed
            self._bindings = bindings
            return
        updated = ReviseDefinition(
            before=before,
            reason="Revise definition",
            content=revised,
            proposed_support=current.proposed_support if current is not None else None,
            evidence=current.evidence if current is not None else (),
        )
        _ = updated.draft()
        if current is None:
            self._operations.append(updated)
        else:
            self._operations[self._operations.index(current)] = updated
        self._edited_fields[before.id] = previous | fields
        self._local_revisions.add(before.id)
        if not isinstance(body, Unset):
            self._explicit_bodies.add(before.id)
        self._bindings = bindings

    def _editing(
        self, before: Definition
    ) -> tuple[Definition, CreateDefinition | None, ReviseDefinition | None, AuthoredContent]:
        """Resolve the latest content while keeping the original lifecycle guard."""
        if isinstance(self, ModelDraft) and before.id in self._children:
            children = self._children[before.id]
            if self._capture(definition=self.get_concept(concept_id=before.id)) == before:
                if before.id in self._local_creations or before.id in self._local_revisions:
                    before = replace(before, body=children.original.body)
                else:
                    before = self._capture(definition=children.original)
        current = self._capture_lifecycle(before=before)
        creation = next(
            (
                item
                for item in self._operations
                if isinstance(item, CreateDefinition) and item.definition_id == before.id
            ),
            None,
        )
        if creation is not None:
            if not isinstance(self, ModelDraft) or creation.draft(scope=self._info.scope) != before:
                raise ValueError("Inspect the latest staged definition in this draft.")
            content = creation.content
        elif current is None:
            content = AuthoredContent(
                name=before.name,
                display_name=before.display_name,
                meaning=before.meaning,
                body=before.body,
                aliases=before.aliases,
                terminology=before.terminology,
                schema_origins=before.schema_origins,
            )
        elif (
            isinstance(current, ReviseDefinition)
            and before.id in self._local_revisions
            and (
                current.before == before
                or (isinstance(self, ModelDraft) and current.draft() == before)
            )
        ):
            before = current.before
            content = current.content
        else:
            raise ValueError("Inspect the same definition before staging another edit")
        return before, creation, current if isinstance(current, ReviseDefinition) else None, content

    def _capture_lifecycle(self, *, before: Definition) -> LifecycleOperation | None:
        if before.scope != self._info.scope:
            raise ValueError("Inspect the definition in this model before editing")
        return next(
            (
                operation
                for operation in self._operations
                if isinstance(operation, (ReviseDefinition, RetireDefinition, RestoreDefinition))
                and operation.before.id == before.id
            ),
            None,
        )

    def _latest_body(self, definition: Definition) -> DefinitionBody:
        """Resolve omitted body fields against the draft's latest inspected revision."""
        if isinstance(self, ModelDraft):
            return self._editing(self._capture(definition=definition))[3].body
        return definition.body

    def edit_concept(  # noqa: PLR0913 - Each field may be preserved independently.
        self,
        *,
        concept: Concept,
        display_name: str | Unset = UNSET,
        meaning: str | Unset = UNSET,
        attributes: Sequence[AttributeDefinition] | Unset = UNSET,
        keys: Sequence[KeyDefinition] | Unset = UNSET,
        aliases: Sequence[str] | Unset = UNSET,
        terminology: Terminology | Unset = UNSET,
        referenced_definitions: Sequence[Definition] = (),
    ) -> None:
        """Stage a concept's drafted meaning and optional replacement collections."""
        RuntimeTypeValidation.require_exact(
            value=concept, expected=Concept, field="Inspected concept"
        )
        current = self._latest_body(concept)
        if not isinstance(current, ConceptDefinition):
            raise TypeError("Inspect a staged concept.")
        body = (
            UNSET
            if isinstance(attributes, Unset) and isinstance(keys, Unset)
            else ConceptDefinition(
                attributes=DomainModelBuilder._selected(
                    value=attributes, existing=current.attributes
                ),
                keys=DomainModelBuilder._selected(value=keys, existing=current.keys),
            )
        )
        self.edit_definition(
            definition=concept,
            display_name=display_name,
            meaning=meaning,
            body=body,
            aliases=aliases,
            terminology=terminology,
            referenced_definitions=referenced_definitions,
        )

    def edit_relationship(  # noqa: PLR0913 - Each field may be preserved independently.
        self,
        *,
        relationship: Definition[RelationshipDefinition],
        display_name: str | Unset = UNSET,
        meaning: str | Unset = UNSET,
        source: Definition[ConceptDefinition] | CompanyDefinitionReference | Unset = UNSET,
        target: Definition[ConceptDefinition] | CompanyDefinitionReference | Unset = UNSET,
        cardinality: RelationshipCardinality | Unset = UNSET,
        aliases: Sequence[str] | Unset = UNSET,
        terminology: Terminology | Unset = UNSET,
    ) -> None:
        """Stage an inspected relationship's directed endpoints and meaning."""
        RuntimeTypeValidation.require_exact(
            value=relationship.body, expected=RelationshipDefinition, field="Relationship"
        )
        current = self._latest_body(relationship)
        if not isinstance(current, RelationshipDefinition):
            raise TypeError("Inspect a staged relationship.")
        from_value = DomainModelBuilder._selected(value=source, existing=current.source_concept_id)
        to_value = DomainModelBuilder._selected(value=target, existing=current.target_concept_id)
        from_id, from_binding = DomainModelBuilder._reference(
            value=from_value, kind=DefinitionKind.CONCEPT
        )
        to_id, to_binding = DomainModelBuilder._reference(
            value=to_value, kind=DefinitionKind.CONCEPT
        )
        self.edit_definition(
            definition=relationship,
            display_name=display_name,
            meaning=meaning,
            aliases=aliases,
            terminology=terminology,
            referenced_definitions=(*from_binding, *to_binding),
            body=RelationshipDefinition(
                source_concept_id=from_id,
                target_concept_id=to_id,
                cardinality=DomainModelBuilder._selected(
                    value=cardinality, existing=current.cardinality
                ),
                relation_type=current.relation_type,
            ),
        )

    def edit_unit(  # noqa: PLR0913 - Each field may be preserved independently.
        self,
        *,
        unit: Definition[UnitDefinition],
        display_name: str | Unset = UNSET,
        meaning: str | Unset = UNSET,
        symbol: str | Unset | None = UNSET,
        ontology_term: OntologyTermReference | Unset | None = UNSET,
        aliases: Sequence[str] | Unset = UNSET,
        terminology: Terminology | Unset = UNSET,
    ) -> None:
        """Stage unit metadata, including a deliberate clearing of an optional term or symbol."""
        RuntimeTypeValidation.require_exact(value=unit.body, expected=UnitDefinition, field="Unit")
        current = self._latest_body(unit)
        if not isinstance(current, UnitDefinition):
            raise TypeError("Inspect a staged unit.")
        self.edit_definition(
            definition=unit,
            display_name=display_name,
            meaning=meaning,
            aliases=aliases,
            terminology=terminology,
            body=UnitDefinition(
                symbol=DomainModelBuilder._selected(value=symbol, existing=current.symbol),
                ontology_term=DomainModelBuilder._selected(
                    value=ontology_term, existing=current.ontology_term
                ),
            ),
        )

    def remove_definition(
        self,
        *,
        definition: Definition,
        replacements: Sequence[Definition | DefinitionId] = (),
    ) -> None:
        """Stage a retirement with explicit replacement identities."""
        self._require_mutable()
        before = DomainModelBuilder._capture(definition=definition)
        if before.id in self._children or self._capture_lifecycle(before=before) is not None:
            raise ValueError("Remove or edit an identity only once within the plan")
        if not SequenceValidation.is_non_string_sequence(value=replacements):
            raise TypeError("Replacements must be a sequence")
        bound: list[Definition] = []
        identities: list[DefinitionId] = []
        for value in replacements:
            if isinstance(value, Definition):
                if value.kind is not before.kind:
                    raise ValueError("Choose replacements of the same definition kind")
                bound.append(value)
                identities.append(value.id)
            else:
                RuntimeTypeValidation.require_exact(
                    value=value, expected=DefinitionId, field="Replacement ID"
                )
                identities.append(value)
        bindings = self._with_bindings(definitions=bound)
        self._operations.append(
            RetireDefinition(
                before=before,
                replacement_ids=identities,
                reason="Retire definition",
            )
        )
        self._local_revisions.add(before.id)
        self._bindings = bindings

    def restore_definition(self, *, definition: Definition) -> None:
        """Stage restoration of the same retired identity and meaning."""
        self._require_mutable()
        before = DomainModelBuilder._capture(definition=definition)
        if before.id in self._children or self._capture_lifecycle(before=before) is not None:
            raise ValueError("Restore or edit an identity only once within the plan")
        self._operations.append(RestoreDefinition(before=before, reason="Restore definition"))
        self._local_revisions.add(before.id)

    def remove_concept(
        self,
        *,
        concept: Concept,
        replacements: Sequence[Definition[ConceptDefinition] | DefinitionId] = (),
    ) -> None:
        """Stage reviewed retirement of an inspected concept."""
        RuntimeTypeValidation.require_exact(
            value=concept, expected=Concept, field="Inspected concept"
        )
        self.remove_definition(definition=concept, replacements=replacements)

    def remove_relationship(
        self,
        *,
        relationship: Definition[RelationshipDefinition],
        replacements: Sequence[Definition[RelationshipDefinition] | DefinitionId] = (),
    ) -> None:
        """Stage reviewed retirement of an inspected relationship."""
        RuntimeTypeValidation.require_exact(
            value=relationship.body, expected=RelationshipDefinition, field="Relationship"
        )
        self.remove_definition(definition=relationship, replacements=replacements)

    def remove_unit(
        self,
        *,
        unit: Definition[UnitDefinition],
        replacements: Sequence[Definition[UnitDefinition] | DefinitionId] = (),
    ) -> None:
        """Stage reviewed retirement of a unit and explicit replacement lineage."""
        RuntimeTypeValidation.require_exact(value=unit.body, expected=UnitDefinition, field="Unit")
        self.remove_definition(definition=unit, replacements=replacements)

    def restore_concept(self, *, concept: Concept) -> None:
        """Stage restoration of a retired concept."""
        RuntimeTypeValidation.require_exact(
            value=concept, expected=Concept, field="Inspected concept"
        )
        self.restore_definition(definition=concept)

    def restore_relationship(self, *, relationship: Definition[RelationshipDefinition]) -> None:
        """Stage restoration of a retired relationship."""
        RuntimeTypeValidation.require_exact(
            value=relationship.body, expected=RelationshipDefinition, field="Relationship"
        )
        self.restore_definition(definition=relationship)

    def restore_unit(self, *, unit: Definition[UnitDefinition]) -> None:
        """Stage restoration of the same reusable unit."""
        RuntimeTypeValidation.require_exact(value=unit.body, expected=UnitDefinition, field="Unit")
        self.restore_definition(definition=unit)

    def _inspected_children(self, *, concept: Concept) -> _ConceptChildren:
        self._require_mutable()
        RuntimeTypeValidation.require_exact(
            value=concept, expected=Concept, field="Inspected concept"
        )
        if isinstance(self, ModelDraft) and concept.id in (
            self._local_creations | self._local_revisions | self._children.keys()
        ):
            if concept != self.get_concept(concept_id=concept.id):
                raise ValueError("Inspect the latest staged concept before editing its children.")
            return self._children.get(concept.id) or _ConceptChildren(
                original=concept, attributes=concept.attributes, keys=concept.keys
            )
        if concept.status is not DefinitionStatus.APPROVED:
            raise ValueError("Inspect an active concept before editing its children")
        pending = self._capture_lifecycle(before=DomainModelBuilder._capture(definition=concept))
        if concept.id in self._explicit_bodies or isinstance(
            pending, (RetireDefinition, RestoreDefinition)
        ):
            raise ValueError("Child edits conflict with the staged whole-body lifecycle change")
        if pending is not None and pending.before != DomainModelBuilder._capture(
            definition=concept
        ):
            raise ValueError("Use one inspected revision of the concept")
        current = self._children.get(concept.id)
        if current is not None and current.original != concept:
            raise ValueError("Use the inspected concept revision captured by the builder")
        return current or _ConceptChildren(
            original=concept, attributes=concept.attributes, keys=concept.keys
        )

    def add_attribute(
        self,
        *,
        concept: Concept,
        attribute: AttributeDefinition,
        referenced_definitions: Sequence[Definition] = (),
    ) -> AttributeId:
        """Stage one already-authored attribute without changing the inspected snapshot."""
        current = self._inspected_children(concept=concept)
        RuntimeTypeValidation.require_exact(
            value=attribute, expected=AttributeDefinition, field="Attribute"
        )
        if any(
            item.id == attribute.id or item.name == attribute.name for item in current.attributes
        ):
            raise ValueError("Use a distinct attribute identity and lookup name")
        bindings = self._with_bindings(definitions=referenced_definitions)
        self._children[concept.id] = replace(
            current,
            attributes=(*current.attributes, attribute),
            changed_attributes=current.changed_attributes | {attribute.id},
        )
        self._bindings = bindings
        return attribute.id

    def edit_attribute(  # noqa: PLR0913 - Preserve each omitted field independently.
        self,
        *,
        concept: Concept,
        attribute: AttributeDefinition,
        display_name: str | Unset = UNSET,
        value_type: AttributeType | Unset = UNSET,
        required: bool | Unset = UNSET,
        collection: CollectionKind | Unset = UNSET,
        min_items: Count | Unset | None = UNSET,
        max_items: Count | Unset | None = UNSET,
        nullability: Nullability | Unset = UNSET,
        constraints: Sequence[ConstraintDefinition] | Unset = UNSET,
        terminology: Terminology | Unset = UNSET,
        referenced_definitions: Sequence[Definition] = (),
    ) -> None:
        """Stage an attribute edit, preserving omitted fields and its stable identity."""
        updated = AttributeDefinition._from_snapshot(  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
            id=attribute.id,
            name=attribute.name,
            display_name=DomainModelBuilder._selected(
                value=display_name, existing=attribute.display_name
            ),
            value_type=DomainModelBuilder._selected(
                value=value_type, existing=attribute.value_type
            ),
            required=DomainModelBuilder._selected(value=required, existing=attribute.required),
            collection=DomainModelBuilder._selected(
                value=collection, existing=attribute.collection
            ),
            min_items=DomainModelBuilder._selected(value=min_items, existing=attribute.min_items),
            max_items=DomainModelBuilder._selected(value=max_items, existing=attribute.max_items),
            nullability=DomainModelBuilder._selected(
                value=nullability, existing=attribute.nullability
            ),
            constraints=DomainModelBuilder._selected(
                value=constraints, existing=attribute.constraints
            ),
            terminology=DomainModelBuilder._selected(
                value=terminology, existing=attribute.terminology
            ),
        )
        if updated == attribute:
            raise ValueError("Change at least one inspected attribute field")
        bindings = self._with_bindings(definitions=referenced_definitions)
        self._replace_attribute(concept=concept, inspected=attribute, updated=updated)
        self._bindings = bindings

    def remove_attribute(self, *, concept: Concept, attribute: AttributeDefinition) -> None:
        """Stage removal of an exact inspected attribute."""
        self._replace_attribute(concept=concept, inspected=attribute, updated=None)

    def _replace_attribute(
        self,
        *,
        concept: Concept,
        inspected: AttributeDefinition,
        updated: AttributeDefinition | None,
    ) -> None:
        current = self._inspected_children(concept=concept)
        if (
            not isinstance(self, ModelDraft) and inspected.id in current.changed_attributes
        ) or concept.get_attribute(attribute_id=inspected.id) != inspected:
            raise ValueError("Use the original, unmodified attribute from this concept revision")
        self._children[concept.id] = replace(
            current,
            attributes=DomainModelBuilder._replace_child(
                items=current.attributes, inspected=inspected, updated=updated
            ),
            changed_attributes=current.changed_attributes | {inspected.id},
        )

    def add_key(self, *, concept: Concept, key: KeyDefinition) -> KeyId:
        """Stage one key with its generated identity."""
        current = self._inspected_children(concept=concept)
        RuntimeTypeValidation.require_exact(value=key, expected=KeyDefinition, field="Key")
        if any(item.id == key.id or item.name == key.name for item in current.keys):
            raise ValueError("Use a distinct key identity and lookup name")
        self._children[concept.id] = replace(
            current,
            keys=(*current.keys, key),
            changed_keys=current.changed_keys | {key.id},
        )
        return key.id

    def edit_key(
        self,
        *,
        concept: Concept,
        key: KeyDefinition,
        display_name: str | Unset = UNSET,
        attributes: Sequence[AttributeId] | Unset = UNSET,
    ) -> None:
        """Stage an edit of the exact inspected key."""
        updated = KeyDefinition._from_snapshot(  # pyright: ignore[reportPrivateUsage]  # noqa: SLF001
            id=key.id,
            name=key.name,
            display_name=DomainModelBuilder._selected(
                value=display_name, existing=key.display_name
            ),
            attributes=DomainModelBuilder._selected(value=attributes, existing=key.attributes),
        )
        if updated == key:
            raise ValueError("Change at least one inspected key field")
        self._replace_key(concept=concept, inspected=key, updated=updated)

    def remove_key(self, *, concept: Concept, key: KeyDefinition) -> None:
        """Stage removal of the exact inspected key."""
        self._replace_key(concept=concept, inspected=key, updated=None)

    def _replace_key(
        self,
        *,
        concept: Concept,
        inspected: KeyDefinition,
        updated: KeyDefinition | None,
    ) -> None:
        current = self._inspected_children(concept=concept)
        if (
            not isinstance(self, ModelDraft) and inspected.id in current.changed_keys
        ) or concept.get_key(key_id=inspected.id) != inspected:
            raise ValueError("Use the original, unmodified key from this concept revision")
        self._children[concept.id] = replace(
            current,
            keys=DomainModelBuilder._replace_child(
                items=current.keys, inspected=inspected, updated=updated
            ),
            changed_keys=current.changed_keys | {inspected.id},
        )

    def _with_child_revisions(
        self,
        *,
        operations: tuple[PlannedOperation, ...],
        reason: str,
    ) -> tuple[PlannedOperation, ...]:
        revised = list(operations)
        for children in self._children.values():
            original = children.original
            body = ConceptDefinition(attributes=children.attributes, keys=children.keys)
            matching = next(
                (
                    (index, item)
                    for index, item in enumerate(revised)
                    if (isinstance(item, ReviseDefinition) and item.before.id == original.id)
                    or (isinstance(item, CreateDefinition) and item.definition_id == original.id)
                ),
                None,
            )
            if matching is None:
                revised.append(
                    ReviseDefinition(
                        before=DomainModelBuilder._capture(definition=original),
                        reason=reason,
                        content=AuthoredContent(
                            name=original.name,
                            display_name=original.display_name,
                            meaning=original.meaning,
                            body=body,
                            aliases=original.aliases,
                            terminology=original.terminology,
                            schema_origins=original.schema_origins,
                        ),
                    )
                )
            else:
                index, old = matching
                revised[index] = replace(old, content=replace(old.content, body=body))
        return tuple(revised)

    def include_case(
        self,
        *,
        case: ReviewCase,
        decision: ContentChangeAction | RejectChanges | MapToPlannedDefinition,
    ) -> None:
        """Capture the inspected case version and the chosen leaf action."""
        self._require_mutable()
        if case.scope != self._info.scope or case.status is not CaseStatus.PENDING:
            raise ValueError("Supply a pending review case from this model")
        captured = IncludeCase(case_id=case.id, expected_version=case.version, decision=decision)
        self._operations.append(captured)
        self._inspected_cases.append(case)

    def correct_mapping(
        self,
        *,
        case: ReviewCase,
        decision: MappingCorrectionAction,
        proposal_ids: Sequence[ProposalId] | None = None,
    ) -> None:
        """Stage a correction for exact occurrences from a reviewed case."""
        self._require_mutable()
        if (
            case.scope != self._info.scope
            or case.status is not CaseStatus.RESOLVED
            or case.kind not in (CaseKind.SOURCE_ALIGNMENT, CaseKind.REFERENCE_ALIGNMENT)
        ):
            raise ValueError("Supply a resolved mapping case from this model")
        self._operations.append(
            CorrectMapping(
                case_id=case.id,
                expected_version=case.version,
                proposal_ids=proposal_ids,
                decision=decision,
                reason=decision.reason,
            )
        )

        self._inspected_cases.append(case)

    def add_change_plan(self, *, plan: ModelChangePlan) -> None:
        """Include immutable, unsubmitted operations at the same inspected revision."""
        self._require_mutable()
        if (
            plan.scope != self._info.scope
            or plan.expected_workspace_revision != self._info.revision
        ):
            raise ValueError("Merge only plans built from this inspected workspace")
        bindings = self._bindings.copy()
        for binding in plan.bindings:
            if bindings.setdefault(binding.id, binding) != binding:
                raise ValueError("Inspect a single revision for every bound definition")
        combined = replace(
            plan,
            bindings=tuple(bindings.values()),
            operations=(*self._operations, *plan.operations),
        )
        self._operations = list(combined.operations)
        self._bindings = bindings

    def change_dependencies(self, *, change: DependencyChangeIntent) -> None:
        """Stage a complete desired selection against the inspected workspace pins."""
        self._require_mutable()
        RuntimeTypeValidation.require_exact(
            value=change, expected=DependencyChangeIntent, field="Dependency change"
        )
        if change.before != self._info.dependencies:
            raise ValueError("Reload the workspace and use its current direct dependency pins")
        if self._dependency_change is not None:
            raise ValueError("Stage one dependency change per reviewed plan")
        if any(
            pin.scope.project_id != self._info.scope.project_id or pin.scope == self._info.scope
            for pin in change.after
        ):
            raise ValueError("Use other published models within the same project")
        self._dependency_change = change

    def _authored(self, item: PlannedOperation) -> PlannedOperation:
        """Attach explicit author intent only to local work without selected support."""
        if self._authorship is None:
            return item
        if isinstance(item, CreateDefinition):
            if item.definition_id in self._local_creations and item.proposed_support is None:
                return replace(item, proposed_support=self._authorship)
        elif (
            isinstance(item, (ReviseDefinition, RestoreDefinition))
            and item.proposed_support is None
        ):
            support = item.before.support
            if support is None or (
                isinstance(support.origin, AuthoredOrigin)
                and not support.qualifications
                and not support.exceptions
                and not support.evidence
            ):
                return replace(item, proposed_support=self._authorship)
        return item

    def build_change_plan(self, *, reason: str) -> ModelChangePlan:
        """Freeze the authoring session at its original inspected revision."""
        if self._sealed is not None and (
            self._last_plan is None or self._last_plan.reason != reason
        ):
            raise InvalidDecisionError(message="This draft is sealed.")
        TextValidation.require_text(value=reason, field="Plan reason")
        last = self._last_plan
        operations = tuple(
            replace(item, reason=reason)
            if DomainModelBuilder._local_operation(
                item=item, creations=self._local_creations, revisions=self._local_revisions
            )
            else item
            for item in self._operations
        )
        operations = tuple(
            self._authored(item)
            for item in self._with_child_revisions(operations=operations, reason=reason)
        )
        bindings = tuple(self._bindings.values())
        if (
            last is not None
            and last.reason == reason
            and last.operations == operations
            and last.bindings == bindings
            and last.dependency_change == self._dependency_change
        ):
            return last
        drafts = tuple(
            item.draft(scope=self._info.scope)
            for item in operations
            if isinstance(item, CreateDefinition)
        )
        owned = {item.id.value for item in drafts}
        issues = ShapeGraphValidationPolicy.validate_model_shapes(
            scope=self._info.scope,
            definitions=(*bindings, *drafts),
            # Confirm qualified revisions in the review transaction, with its exact closure.
            defer_pinned_references=bool(self._info.dependencies),
        )
        if any(
            len(issue.path) < _OWNED_ISSUE_PATH_LENGTH or issue.path[1] in owned for issue in issues
        ):
            raise ValueError("Inspect the plan's typed references and structured value graph")
        plan = ModelChangePlan(
            id=ChangePlanId(value=uuid4().hex),
            scope=self._info.scope,
            expected_workspace_revision=self._info.revision,
            reason=reason,
            bindings=bindings,
            operations=operations,
            dependency_change=self._dependency_change,
        )
        self._last_plan = plan
        return plan

    @staticmethod
    def _selected[T](*, value: T | Unset, existing: T) -> T:
        """Reuse the current field value when the edit leaves it unset."""
        return existing if isinstance(value, Unset) else value

    @staticmethod
    def _reference(
        *,
        value: Definition | DefinitionReference,
        kind: DefinitionKind,
    ) -> tuple[DefinitionReference, tuple[Definition, ...]]:
        """Resolve a definition reference and capture the inspected revision when supplied."""
        if isinstance(value, Definition):
            if value.kind is not kind:
                raise ValueError("Supply an inspected definition with the requested kind")
            return value.id, (value,)
        return value, ()

    @staticmethod
    def _capture(*, definition: Definition) -> Definition:
        """Snapshot the definition revision and preserve its exact identity and metadata."""
        if type(definition) is Definition:
            return definition
        return Definition(
            id=definition.id,
            scope=definition.scope,
            revision=definition.revision,
            name=definition.name,
            display_name=definition.display_name,
            meaning=definition.meaning,
            body=definition.body,
            aliases=definition.aliases,
            terminology=definition.terminology,
            origin=definition.origin,
            status=definition.status,
            basis=definition.basis,
            decision_ids=definition.decision_ids,
            rationale=definition.rationale,
            baseline_definition_id=definition.baseline_definition_id,
            replacement_ids=definition.replacement_ids,
            schema_origins=definition.schema_origins,
            evidence=definition.evidence,
            support=definition.support,
        )

    @staticmethod
    def _local_operation(
        *,
        item: PlannedOperation,
        creations: set[DefinitionId],
        revisions: set[DefinitionId],
    ) -> bool:
        """Identify operations targeting definitions already created or revised in this plan."""
        if isinstance(item, CreateDefinition):
            return item.definition_id in creations
        if isinstance(item, (IncludeCase, CorrectMapping)):
            return False
        return item.before.id in revisions

    @staticmethod
    def _replace_child[T](
        *, items: tuple[T, ...], inspected: T, updated: T | None
    ) -> tuple[T, ...]:
        """Replace or remove the inspected child while preserving sibling order."""
        result: list[T] = []
        for item in items:
            if item != inspected:
                result.append(item)
            elif updated is not None:
                result.append(updated)
        return tuple(result)

    @staticmethod
    def _process_bindings(*, body: DefinitionBody) -> tuple[Definition, ...]:
        """Collect the exact inspected model definitions supplied by process activities."""
        if not isinstance(body, ProcessDefinition):
            return ()
        captured: list[Definition] = []
        for item in body.referenced_definitions:
            if not isinstance(item, Definition):
                raise TypeError("Use exact inspected SDK model definitions in process activities")
            captured.append(item)
        return tuple(captured)


class ModelDraft(DomainModelBuilder):
    """Edit a detached connected change against the model revision inspected at creation."""

    def get_concept(
        self, *, concept_id: DefinitionId | None = None, name: str | None = None
    ) -> Concept:
        """Read the latest locally staged concept by exact ID or lookup name."""
        LookupNamingPolicy.require_selector(name=name, item_id=concept_id, id_type=DefinitionId)
        for operation in self._with_child_revisions(
            operations=tuple(self._operations), reason="Inspect staged concept"
        ):
            if isinstance(operation, CreateDefinition):
                item = operation.draft(scope=self._info.scope)
            elif isinstance(operation, (ReviseDefinition, RestoreDefinition)):
                item = operation.draft()
            else:
                continue
            if item.id == concept_id or item.name == name:
                value = Definition.typed_definition(
                    value=item, body_type=ConceptDefinition, view_type=Concept
                )
                if isinstance(value, Concept):
                    return value
        raise DefinitionNotFoundError

    def revise_support(
        self, *, definition: Definition, support: ProposedSupport, evidence: Sequence[Evidence]
    ) -> None:
        """Stage new reviewed support while retaining the original revision guard."""
        self._require_mutable()
        before = self._capture(definition=definition)
        current = self._capture_lifecycle(before=before)
        if current is not None:
            if not isinstance(current, ReviseDefinition) or current.before != before:
                raise ValueError("Inspect the original active definition.")
            updated = replace(current, proposed_support=support, evidence=tuple(evidence))
            self._operations[self._operations.index(current)] = updated
        else:
            content = AuthoredContent(
                name=before.name,
                display_name=before.display_name,
                meaning=before.meaning,
                body=before.body,
                aliases=before.aliases,
                terminology=before.terminology,
                schema_origins=before.schema_origins,
            )
            self._operations.append(
                ReviseDefinition(
                    before=before,
                    content=content,
                    reason="Revise support",
                    proposed_support=support,
                    evidence=tuple(evidence),
                )
            )
            self._local_revisions.add(before.id)


@final
class DraftSession(ModelDraft):
    """Own the submission boundary reserved for drafts opened on the model handle."""

    @contextmanager
    def submission(
        self, *, reason: str, actor: str, key: str | None
    ) -> Generator[tuple[ModelChangePlan, tuple[ReviewCase, ...]]]:
        """Freeze across the await and permit only an identical keyed replay after success."""
        request = (reason, actor, key)
        if self._submitting or (
            self._sealed is not None and (key is None or self._sealed != request)
        ):
            raise InvalidDecisionError(message="This draft is sealed or being submitted.")
        plan = self.build_change_plan(reason=reason)
        self._submitting = True
        try:
            yield plan, tuple(self._inspected_cases)
            self._sealed = request
        finally:
            self._submitting = False
