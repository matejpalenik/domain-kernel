"""Assess selected business shapes for JSON Schema 2020-12."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.modeling.domain.interchange import (
    JSON_SCHEMA_MAPPING,
    MappingDescriptor,
    ProjectionFeature,
    ProjectionFinding,
    ProjectionLocation,
    RepresentationSupport,
    ValidationResponsibility,
)
from domain_kernel.modeling.domain.projection_analysis import blocked_feature, host_feature
from domain_kernel.shared.domain.enums.collection_kind import CollectionKind
from domain_kernel.shared.domain.enums.constraint_language import ConstraintLanguage
from domain_kernel.shared.domain.enums.data_type import DataType
from domain_kernel.shared.domain.enums.nullability import Nullability
from domain_kernel.shared.domain.enums.value_set_membership import ValueSetMembership
from domain_kernel.shared.domain.value_objects.acceptance_check_definition import (
    AcceptanceCheckDefinition,
)
from domain_kernel.shared.domain.value_objects.collection_semantics_obligation import (
    CollectionSemanticsObligation,
)
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.concept_reference_type import ConceptReferenceType
from domain_kernel.shared.domain.value_objects.iri import Iri
from domain_kernel.shared.domain.value_objects.key_enforcement_obligation import (
    KeyEnforcementObligation,
)
from domain_kernel.shared.domain.value_objects.meaning_text import MeaningText
from domain_kernel.shared.domain.value_objects.ontology_module_definition import (
    OntologyModuleDefinition,
)
from domain_kernel.shared.domain.value_objects.reference_target_obligation import (
    ReferenceTargetObligation,
)
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition
from domain_kernel.shared.domain.value_objects.relationship_enforcement_obligation import (
    RelationshipEnforcementObligation,
)
from domain_kernel.shared.domain.value_objects.rule_definition import RuleDefinition
from domain_kernel.shared.domain.value_objects.scalar_value_type import ScalarValueType
from domain_kernel.shared.domain.value_objects.semantic_link_definition import (
    SemanticLinkDefinition,
)
from domain_kernel.shared.domain.value_objects.structured_value_definition import (
    StructuredValueDefinition,
)
from domain_kernel.shared.domain.value_objects.unit_definition import UnitDefinition
from domain_kernel.shared.domain.value_objects.value_set_definition import ValueSetDefinition
from domain_kernel.shared.domain.value_objects.value_set_type import ValueSetType

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from domain_kernel.modeling.domain.schema_selection import SelectedDefinition
    from domain_kernel.shared.domain.entities.attribute_definition import AttributeDefinition
    from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
        PinnedDefinitionReference,
    )

JSON_SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"
MAPPING = MappingDescriptor(
    id=JSON_SCHEMA_MAPPING,
    vocabulary_iri=Iri(value=JSON_SCHEMA_DIALECT),
    supported_capabilities=(
        "object_presence",
        "array_bounds",
        "typed_envelopes",
        "unit_annotations",
    ),
    adapter_versions=(),
)


def _supported(
    *,
    location: ProjectionLocation,
    feature: ProjectionFeature,
    message: str,
    annotation: bool = False,
) -> ProjectionFinding:
    return ProjectionFinding(
        location=location,
        feature=feature,
        explanation=MeaningText(value=message),
        representation=RepresentationSupport.ANNOTATED
        if annotation
        else RepresentationSupport.NATIVE,
        validation=ValidationResponsibility.NOT_APPLICABLE
        if annotation
        else ValidationResponsibility.TARGET,
    )


def _field_findings(
    *, owner: PinnedDefinitionReference, field: AttributeDefinition
) -> Iterator[ProjectionFinding]:
    location = ProjectionLocation(definition=owner, member=field.id)
    value = field.value_type
    yield _supported(
        location=location,
        feature=ProjectionFeature.FIELD_PRESENCE,
        message="Object presence follows the field's independent required flag.",
    )
    if field.collection is not CollectionKind.SINGLE:
        yield _supported(
            location=location,
            feature=ProjectionFeature.ITEM_BOUNDS,
            message="A present array must satisfy the declared minimum and maximum.",
        )
    if field.nullability is Nullability.ALLOWED:
        yield _supported(
            location=location,
            feature=ProjectionFeature.NULLABILITY,
            message="A present single value may explicitly be null.",
        )
    if isinstance(value, ScalarValueType) and value.decimal is not None:
        yield blocked_feature(
            location=location,
            feature=ProjectionFeature.DECIMAL_FACETS,
            message="Use the complete bundle for exact decimal precision and scale.",
        )
    if isinstance(value, ConceptReferenceType):
        yield host_feature(
            location=location,
            feature=ProjectionFeature.REFERENCE_TARGET,
            message="Resolve and verify the exact referenced record identity and target type.",
            obligation=ReferenceTargetObligation(owner=owner, attribute=field.id),
        )
    if field.collection is CollectionKind.SET:
        yield _set_equality(owner=owner, field=field, location=location)
    for constraint in field.constraints:
        if constraint.language is not ConstraintLanguage.TEXT:
            yield blocked_feature(
                location=location,
                feature=ProjectionFeature.CONSTRAINT,
                message="Select a target that supports the authored field constraint.",
            )


def _set_equality(
    *, owner: PinnedDefinitionReference, field: AttributeDefinition, location: ProjectionLocation
) -> ProjectionFinding:
    value = field.value_type
    if isinstance(value, ValueSetType) or (
        isinstance(value, ScalarValueType)
        and value.data_type in (DataType.STRING, DataType.BOOLEAN)
    ):
        return _supported(
            location=location,
            feature=ProjectionFeature.VALUE_EQUALITY,
            message="Array uniqueness preserves exact string, code or boolean equality.",
        )
    return host_feature(
        location=location,
        feature=ProjectionFeature.VALUE_EQUALITY,
        message="Reject duplicates using typed equality before interpreting the array as a set.",
        obligation=CollectionSemanticsObligation(owner=owner, attribute=field.id),
    )


def json_findings(*, selected: Sequence[SelectedDefinition]) -> tuple[ProjectionFinding, ...]:
    """Assess the complete selected JSON shape and its supporting definitions."""
    return tuple(row for item in selected for row in _definition_findings(item=item))


def _definition_findings(*, item: SelectedDefinition) -> Iterator[ProjectionFinding]:  # noqa: C901, PLR0912
    body = item.definition.body
    owner = item.pin
    location = ProjectionLocation(definition=owner)
    if isinstance(body, (ConceptDefinition, StructuredValueDefinition)):
        yield _supported(
            location=location,
            feature=ProjectionFeature.DEFINITION,
            message="The record shape has a stable scoped definition identity.",
        )
        for field in body.attributes:
            yield from _field_findings(owner=owner, field=field)
    if isinstance(body, ConceptDefinition):
        for key in body.keys:
            yield host_feature(
                location=ProjectionLocation(definition=owner, member=key.id),
                feature=ProjectionFeature.KEY,
                message="Enforce this business key across records.",
                obligation=KeyEnforcementObligation(owner=owner, key=key.id),
            )
    if isinstance(body, StructuredValueDefinition) and body.quantity is not None:
        yield _supported(
            location=location,
            feature=ProjectionFeature.QUANTITY_BINDING,
            annotation=True,
            message="Quantity annotations preserve both fields and the optional quantity kind.",
        )
    if isinstance(body, RelationshipDefinition):
        yield host_feature(
            location=location,
            feature=ProjectionFeature.RELATIONSHIP,
            message="Verify target resolution, distinct identities and inverse participation.",
            obligation=RelationshipEnforcementObligation(relationship=owner),
        )
    if isinstance(body, UnitDefinition):
        yield _supported(
            location=location,
            feature=ProjectionFeature.UNIT_DEFINITION,
            annotation=True,
            message="Unit identity and terminology are preserved as schema metadata.",
        )
    if isinstance(body, ValueSetDefinition):
        yield _supported(
            location=location,
            feature=ProjectionFeature.KNOWN_CODES,
            message="Preserve closed code constraints or known codes for an open vocabulary.",
            annotation=body.membership is ValueSetMembership.OPEN,
        )
        for member in body.members:
            if member.unit is not None:
                yield _supported(
                    location=ProjectionLocation(definition=owner, member=member.code),
                    feature=ProjectionFeature.UNIT_REFERENCE,
                    annotation=True,
                    message="The code stays a string and retains its exact reusable-unit binding.",
                )
    if isinstance(body, (SemanticLinkDefinition, OntologyModuleDefinition)):
        yield blocked_feature(
            location=location,
            feature=ProjectionFeature.FORMAL_SEMANTICS,
            message="Use RDF or the complete bundle for the reviewed formal semantics.",
        )
    if isinstance(body, RuleDefinition):
        yield blocked_feature(
            location=location,
            feature=ProjectionFeature.CONSTRAINT,
            message="Select a mapping that supports the reviewed rule.",
        )
    if isinstance(body, AcceptanceCheckDefinition):
        yield _supported(
            location=location,
            feature=ProjectionFeature.MODEL_CHECK,
            annotation=True,
            message="Publication acceptance results remain model metadata.",
        )
    if item.definition.terminology.labels or item.definition.terminology.descriptions:
        yield _supported(
            location=location,
            feature=ProjectionFeature.TERMINOLOGY,
            annotation=True,
            message="Keep localized labels and descriptions in the manifest.",
        )
