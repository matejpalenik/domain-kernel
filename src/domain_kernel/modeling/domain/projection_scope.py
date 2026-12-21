"""Preserve applicable review scope and executable receiver duties for bounded exchanges."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from typing import TYPE_CHECKING, final

from domain_kernel.modeling.domain.bundle_shapes import wire_shape
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.interchange import (
    JsonSchemaProjectionFormat,
    LinkmlProjectionFormat,
    ProjectionAvailability,
    ProjectionFeature,
    ProjectionLocation,
)
from domain_kernel.modeling.domain.portable.records import DecisionSummary
from domain_kernel.modeling.domain.portable_json import read_portable_object
from domain_kernel.modeling.domain.projection_analysis import (
    blocked_feature,
    host_feature,
    make_assessment,
)
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.value_objects.collection_semantics_obligation import (
    CollectionSemanticsObligation,
)
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.concept_reference_type import ConceptReferenceType
from domain_kernel.shared.domain.value_objects.definition_support import QualificationKind
from domain_kernel.shared.domain.value_objects.effective_interval_obligation import (
    EffectiveIntervalObligation,
)
from domain_kernel.shared.domain.value_objects.key_enforcement_obligation import (
    KeyEnforcementObligation,
)
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.domain.value_objects.reference_target_obligation import (
    ReferenceTargetObligation,
)
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition
from domain_kernel.shared.domain.value_objects.relationship_enforcement_obligation import (
    RelationshipEnforcementObligation,
)
from domain_kernel.shared.domain.value_objects.structured_value_definition import (
    StructuredValueDefinition,
)
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.modeling.domain.identifiers.attribute_id import AttributeId
    from domain_kernel.modeling.domain.interchange import (
        MappingDescriptor,
        ProjectionAssessment,
        ProjectionFinding,
        ProjectionFormat,
    )
    from domain_kernel.modeling.domain.portable.bundle import DomainModelBundle
    from domain_kernel.modeling.domain.portable.records import AttemptBinding
    from domain_kernel.modeling.domain.schema_selection import SelectedDefinition
    from domain_kernel.shared.diagnostics.issue import Issue
    from domain_kernel.shared.domain.types.consumer_obligation import ConsumerObligation
    from domain_kernel.shared.domain.types.definition_reference import DefinitionReference
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion
    from domain_kernel.shared.json_value import JsonValue


def wire(value: object) -> JsonValue:
    """Render a public wire value without private workspace records."""
    return wire_shape(hint=type(value)).render(value)


def _review(item: SelectedDefinition, request: ProjectionFormat) -> Iterator[ProjectionFinding]:
    support = item.definition.support
    location = ProjectionLocation(definition=item.pin)
    if (
        support is None
        or support.exceptions
        # A fresh LinkML proposal cannot inherit the source's applicability.
        or (isinstance(request, LinkmlProjectionFormat) and support.qualifications)
        or any(q.kind is not QualificationKind.INTERVAL for q in support.qualifications)
    ):
        yield blocked_feature(
            location=location,
            feature=ProjectionFeature.REVIEW_SCOPE,
            message=(
                "This profile cannot enforce the reviewed condition or attribution exception. "
                "Select a reviewed derivation or use the complete bundle."
            ),
        )
        return
    for interval in support.qualifications:
        yield host_feature(
            location=location,
            feature=ProjectionFeature.REVIEW_SCOPE,
            message="Apply this revision only within its half-open effective interval.",
            obligation=EffectiveIntervalObligation(
                owner=item.pin, valid_from=interval.valid_from, valid_until=interval.valid_until
            ),
        )


def _support(item: SelectedDefinition) -> JsonValue:
    support = item.definition.support
    if support is None:
        raise ValueError("Restore the published support")
    return {
        "owner": wire(item.pin),
        "basis": item.definition.basis.value,
        "binding": support.binding_digest.value,
        "content": support.content_digest.value,
        "decisions": [decision.id.value for decision in support.decisions],
        "evidence": [
            {
                "id": citation.id.value,
                "source": citation.source.source_id.value,
                "revision": citation.source.revision_id.value,
            }
            for citation in item.definition.evidence
        ],
        "witness_groups": [wire(group) for group in support.evidence],
        "qualifications": [
            wire(q) for q in support.qualifications if q.kind is QualificationKind.INTERVAL
        ],
    }


def _scopes(
    bundle: DomainModelBundle, selected: set[PinnedDefinitionReference]
) -> Iterator[JsonValue]:
    candidate = bundle.publication.candidate
    if not candidate.discovery_scopes:
        return
    model = bundle.model_version
    pins = {
        (pin.definition_id, pin.definition_revision): pin for pin in selected if pin.model == model
    }
    bindings: dict[DiscoveryRunId, list[AttemptBinding]] = defaultdict(list)
    for decision in candidate.decision_summaries:
        if (
            isinstance(decision, DecisionSummary)
            and (decision.definition_id, decision.revision) in pins
        ):
            for link in decision.attempts:
                bindings[link.run_id].append(link)
    for scope in candidate.discovery_scopes:
        if links := bindings.get(scope.run_id):
            versions = {link.version for link in links}
            gaps = {gap for link in links for gap in link.gap_ids}
            yield {
                "model": wire(model),
                "run": scope.run_id.value,
                "retained": [wire(pins[key]) for key in scope.retained if key in pins],
                "attempts": [
                    {"version": a.version, "status": a.status.value}
                    for a in scope.attempts
                    if a.version in versions
                ],
                "gaps": [
                    {
                        "id": gap.id.value,
                        "code": gap.code,
                        "disposition": gap.disposition.value,
                        "decision": gap.decision_id.value,
                        "qualification": gap.qualification.value if gap.qualification else None,
                    }
                    for gap in scope.gaps
                    if gap.id in gaps
                ],
            }


@final
class _Duties:
    """Resolve relative owner and target names once within the approved selection."""

    def __init__(self, selected: Sequence[SelectedDefinition]) -> None:
        self._selected = {item.pin: item.definition for item in selected}
        self._pins = {(pin.model, pin.definition_id): pin for pin in self._selected}

    def _target(
        self, owner: ModelVersion, reference: DefinitionReference
    ) -> PinnedDefinitionReference:
        if isinstance(reference, PinnedDefinitionReference):
            if reference not in self._selected:
                raise ValueError("Include the exact pinned target")
            return reference
        if not isinstance(reference, DefinitionId):
            raise TypeError("Select an exact released definition for this obligation")
        return self._pins[owner, reference]

    def resolve(self, duty: ConsumerObligation) -> ConsumerObligation:
        """Attach the participating members, exact endpoints and bounds."""
        if isinstance(duty, EffectiveIntervalObligation):
            return duty
        if isinstance(duty, RelationshipEnforcementObligation):
            owner = duty.relationship.model
            relation = self._selected[duty.relationship].body
            if not isinstance(relation, RelationshipDefinition):
                raise TypeError("Restore the reviewed relationship")
            return replace(
                duty,
                source=self._target(owner, relation.source_concept_id),
                target=self._target(owner, relation.target_concept_id),
                cardinality=relation.cardinality,
            )
        body = self._selected[duty.owner].body
        if isinstance(duty, KeyEnforcementObligation) and isinstance(body, ConceptDefinition):
            key = next(k for k in body.keys if k.id == duty.key)
            return replace(duty, attributes=key.attributes)
        if isinstance(body, (ConceptDefinition, StructuredValueDefinition)) and isinstance(
            duty, (ReferenceTargetObligation, CollectionSemanticsObligation)
        ):
            field = next(a for a in body.attributes if a.id == duty.attribute)
            if isinstance(duty, CollectionSemanticsObligation):
                return replace(
                    duty,
                    required=field.required,
                    minimum=field.min_items.value if field.min_items else 0,
                    maximum=field.max_items.value if field.max_items else None,
                )
            if isinstance(field.value_type, ConceptReferenceType):
                return replace(
                    duty, target=self._target(duty.owner.model, field.value_type.concept)
                )
        raise ValueError("Resolve each receiver check against its declared member")

    def record(self, duty: ConsumerObligation) -> JsonValue:
        """Resolve member names only within the obligation's owning revision."""
        owner = (
            duty.relationship if isinstance(duty, RelationshipEnforcementObligation) else duty.owner
        )
        body = self._selected[owner].body
        names = (
            {field.id: field.name for field in body.attributes}
            if isinstance(body, (ConceptDefinition, StructuredValueDefinition))
            else {}
        )
        return obligation_record(duty=duty, names=names)


def obligation_record(*, duty: ConsumerObligation, names: Mapping[AttributeId, str]) -> JsonValue:
    """Supply parameters that a receiver can enforce without the SDK."""
    parameters: dict[str, JsonValue]
    if isinstance(duty, RelationshipEnforcementObligation):
        owner = duty.relationship
        member = owner.definition_id.value
        parameters = {
            "source": wire(duty.source),
            "target": wire(duty.target),
            "bounds": wire(duty.cardinality),
            "direction": "source_to_target",
        }
    elif isinstance(duty, EffectiveIntervalObligation):
        owner = duty.owner
        member = owner.definition_id.value
        parameters = {
            "valid_from": duty.valid_from.isoformat() if duty.valid_from else None,
            "valid_until": duty.valid_until.isoformat() if duty.valid_until else None,
            "bounds": "[start,end)",
        }
    else:
        owner = duty.owner
        if isinstance(duty, KeyEnforcementObligation):
            member = duty.key.value
            parameters = {
                "attributes": [{"id": a.value, "name": names[a]} for a in duty.attributes],
                "unique_across": "records",
            }
        elif isinstance(duty, ReferenceTargetObligation):
            member = duty.attribute.value
            parameters = {"field": names[duty.attribute], "target": wire(duty.target)}
        else:
            member = duty.attribute.value
            parameters = {
                "field": names[duty.attribute],
                "required": duty.required,
                "minimum": duty.minimum,
                "maximum": duty.maximum,
                "ordered": False,
                "unique": True,
            }
    return {
        "owner": wire(owner),
        "member": member,
        "check": duty.kind,
        "scope": wire(owner.model),
        "parameters": parameters,
    }


def assess_selection(  # noqa: PLR0913 - Each input belongs to the exact analyzed selection.
    *,
    bundle: DomainModelBundle,
    archives: Sequence[DomainModelBundle],
    selected: Sequence[SelectedDefinition],
    request: ProjectionFormat,
    mapping: MappingDescriptor,
    findings: Sequence[ProjectionFinding],
    issues: Sequence[Issue] = (),
) -> ProjectionAssessment:
    """Bind the normalized projection to portable support and receiver checks."""
    duties = _Duties(selected)
    rows = tuple(
        replace(row, obligations=tuple(duties.resolve(duty) for duty in row.obligations))
        if row.obligations
        else row
        for row in findings
    ) + tuple(row for item in selected for row in _review(item, request))
    pins = tuple(item.pin for item in selected)
    owners = {pin.model for pin in pins}
    selected_pins = set(pins)
    disclosure: dict[str, JsonValue] = {}
    omissions = ["private_review_history"]
    if request.disclosure.publisher:
        disclosure["publisher"] = bundle.approval.actor
    else:
        omissions.append("publisher")
    if request.disclosure.approval_reason:
        disclosure["approval_reason"] = bundle.approval.reason
    else:
        omissions.append("approval_reason")
    if any(owner != bundle.model_version for owner in owners):
        omissions.append("dependency_approval_fields")
    metadata: dict[str, JsonValue] = {
        "model": wire(bundle.model_version),
        "mapping": mapping.id.value,
        "base_iri": request.base_iri.value,
        "adapter_versions": dict(mapping.adapter_versions),
        "syntax": "json"
        if isinstance(request, JsonSchemaProjectionFormat)
        else request.syntax.value,
        "selected": [wire(pin) for pin in pins],
        "dependencies": [
            wire(archive.model_version)
            for archive in archives
            if archive.model_version in owners and archive.model_version != bundle.model_version
        ],
        "support": [_support(item) for item in selected],
        "discovery_scopes": [
            scope for archive in archives for scope in _scopes(archive, selected_pins)
        ],
        "disclosure": disclosure,
        "omissions": omissions,
        "obligations": [
            duties.record(duty)
            for duty in dict.fromkeys(d for row in rows for d in row.obligations)
        ],
    }
    return make_assessment(
        model=bundle.model_version,
        request=request,
        availability=ProjectionAvailability.AVAILABLE,
        mapping=mapping,
        findings=rows,
        issues=issues,
        selected=pins,
        omissions=tuple(omissions),
        metadata=CanonicalJson.encode(value=metadata),
    )


def portable_metadata(
    report: ProjectionAssessment, *, details: dict[str, JsonValue], duties_key: str = "obligations"
) -> dict[str, JsonValue]:
    """Carry the checked selection and the same duties in each transport."""
    data = read_portable_object(
        payload=report.metadata,
        expected_hash=None,
        max_bytes=64 * 1024 * 1024,
        resource="projection metadata",
    )
    data["assessment"] = report.content_hash.value
    data[duties_key] = data.pop("obligations")
    data.update(details)
    data["metadata_hash"] = Hashing.hash_json(value=data).value
    return data
