"""Stable, owner-relative selections of existing business assertions."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Self, final

from domain_kernel.modeling.domain.identifiers.attribute_id import AttributeId
from domain_kernel.shared.domain.codecs.record_projection import RecordProjection
from domain_kernel.shared.domain.value_objects.business_decision_definition import (
    BusinessDecisionDefinition,
)
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.domain.value_objects.process_definition import ProcessDefinition
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition
from domain_kernel.shared.domain.value_objects.rule_definition import RuleDefinition
from domain_kernel.shared.domain.value_objects.structured_value_definition import (
    StructuredValueDefinition,
)
from domain_kernel.shared.domain.value_objects.value_set_definition import ValueSetDefinition
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.validators.text_validation import TextValidation

if TYPE_CHECKING:
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody
    from domain_kernel.shared.domain.types.process_node_id import ProcessNodeId
    from domain_kernel.shared.domain.value_objects.decision_rule import DecisionRule


class AttributionPart(StrEnum):
    """Select a keyed member or an explicit bound role, never an array offset."""

    ATTRIBUTE = "attribute"
    KEY = "key"
    CONSTRAINT = "constraint"
    MEMBER = "member"
    ACTIVITY = "activity"
    EVENT = "event"
    GATEWAY = "gateway"
    ROLE = "role"
    FLOW = "flow"
    CONDITION = "condition"
    INPUT = "input"
    OUTPUT = "output"
    RULE = "rule"
    INCOMING = "incoming"
    OUTGOING = "outgoing"


_PROJECTION = RecordProjection(records=None, enums=None, omissions={})


def digest(value: object) -> ContentHash:
    """Hash the complete typed content, independently of storage omission rules."""
    return Hashing.hash_json(value=_PROJECTION.project(value=value, utc_times=True))


def _rule(rule: DecisionRule) -> DecisionRule:
    return replace(
        rule,
        condition_ids=sorted(rule.condition_ids, key=lambda item: item.value),
        output_values=sorted(rule.output_values, key=lambda item: item[0]),
    )


def normalized_body(body: DefinitionBody) -> DefinitionBody:
    """Rule order is meaningful. Conjunctive condition IDs and named outputs are sets."""
    if isinstance(body, BusinessDecisionDefinition):
        return replace(body, rules=tuple(_rule(rule) for rule in body.rules))
    return body


type _Parts = dict[tuple[AttributionPart, str, AttributeId | None], object]
_AMBIGUOUS: Final = object()


def _add(
    parts: _Parts, part: AttributionPart, key: str, item: object, owner: AttributeId | None = None
) -> None:
    identity = (part, key, owner)
    parts[identity] = _AMBIGUOUS if identity in parts else item


def _structured(parts: _Parts, body: ConceptDefinition | StructuredValueDefinition) -> None:
    attributes = {field.id: field for field in body.attributes}
    for field in body.attributes:
        _add(parts, AttributionPart.ATTRIBUTE, field.id.value, field)
        owner = (
            field.name,
            field.value_type,
            field.required,
            field.collection,
            field.min_items,
            field.max_items,
            field.nullability,
        )
        for constraint in field.constraints:
            _add(parts, AttributionPart.CONSTRAINT, constraint.id, (owner, constraint), field.id)
    if isinstance(body, ConceptDefinition):
        for key in body.keys:
            members = tuple(attributes[item] for item in key.attributes)
            _add(parts, AttributionPart.KEY, key.id.value, (key, members))


def _decision(parts: _Parts, body: BusinessDecisionDefinition) -> None:
    inputs = {item.id: item for item in body.inputs}
    conditions = {
        item.id: (item, tuple(inputs[key] for key in item.input_ids)) for item in body.conditions
    }
    outputs = {item.id: item for item in body.outputs}
    for identity, (condition, parameters) in conditions.items():
        target_condition = (condition, parameters) if parameters else condition
        _add(parts, AttributionPart.CONDITION, identity.value, target_condition)
    for row in body.rules:
        rule = _rule(row)
        target = (
            rule,
            tuple(conditions[key] for key in rule.condition_ids),
            tuple(outputs[key] for key, _ in rule.output_values),
        )
        _add(parts, AttributionPart.RULE, rule.id, target)
    for parameter in body.inputs:
        _add(parts, AttributionPart.INPUT, parameter.id, parameter)
    for output in body.outputs:
        _add(parts, AttributionPart.OUTPUT, output.id, output)


def _process(parts: _Parts, body: ProcessDefinition) -> None:
    roles = {role.id: role for role in body.roles}
    nodes: dict[ProcessNodeId, object] = {node.id: node for node in (*body.events, *body.gateways)}
    for activity in body.activities:
        assignment = tuple(roles[item] for item in activity.role_ids)
        nodes[activity.id] = (activity, assignment) if assignment else activity
        _add(parts, AttributionPart.ACTIVITY, activity.id.value, nodes[activity.id])
    for event in body.events:
        _add(parts, AttributionPart.EVENT, event.id.value, event)
    for gateway in body.gateways:
        _add(parts, AttributionPart.GATEWAY, gateway.id.value, gateway)
    for role in body.roles:
        _add(parts, AttributionPart.ROLE, role.id.value, role)
    guards = {item.id: item for item in body.conditions}
    for condition in body.conditions:
        _add(parts, AttributionPart.CONDITION, condition.id.value, condition)
    for flow in body.flows:
        guard = None if flow.condition_id is None else guards[flow.condition_id]
        target = (flow, nodes[flow.source_id], nodes[flow.target_id], guard)
        _add(parts, AttributionPart.FLOW, flow.id.value, target)


def _parts(body: DefinitionBody) -> _Parts:
    parts: _Parts = {}

    if isinstance(body, (ConceptDefinition, StructuredValueDefinition)):
        _structured(parts, body)
    elif isinstance(body, BusinessDecisionDefinition):
        _decision(parts, body)
    elif isinstance(body, ProcessDefinition):
        _process(parts, body)
    else:
        _other_parts(body, parts)
    return parts


def _other_parts(body: DefinitionBody, parts: _Parts) -> None:
    if isinstance(body, RuleDefinition):
        for constraint in body.constraints:
            _add(parts, AttributionPart.CONSTRAINT, constraint.id, constraint)
    elif isinstance(body, ValueSetDefinition):
        for member in body.members:
            _add(parts, AttributionPart.MEMBER, member.code.value, member)
    elif isinstance(body, RelationshipDefinition):
        # Preserve the existing digest for relationships without a typed predicate.
        predicate = () if body.relation_type is None else (body.relation_type,)
        relationship = (body.source_concept_id, body.target_concept_id, *predicate)
        for direction, bounds in (
            (AttributionPart.OUTGOING, body.cardinality.outgoing),
            (AttributionPart.INCOMING, body.cardinality.incoming),
        ):
            _add(parts, direction, "minimum", (*relationship, bounds.minimum))
            _add(parts, direction, "maximum", (*relationship, bounds.maximum))


@final
class AttributionIndex:
    """Index one inspected body on first use, leaving whole-definition support unindexed."""

    def __init__(self, *, body: DefinitionBody) -> None:
        """Keep the index local to this selection or inventory check."""
        self._body: Final = body
        self._parts: _Parts | None = None

    def target_digest(
        self, *, part: AttributionPart, key: str, attribute_id: AttributeId | None
    ) -> ContentHash:
        """Bind the selected content to its owner, including an unbounded maximum."""
        if self._parts is None:
            self._parts = _parts(self._body)
        identity = (part, key, attribute_id)
        if identity not in self._parts:
            raise ValueError("unknown_support_target")
        target = self._parts[identity]
        if target is _AMBIGUOUS:
            raise ValueError("ambiguous_support_target")
        return digest((self._body.kind, part, key, attribute_id, target))

    def check(self, *, selector: AttributionSelector) -> None:
        """Reject a changed target even when its local identity still exists."""
        if selector.digest != self.target_digest(
            part=selector.part, key=selector.key, attribute_id=selector.attribute_id
        ):
            raise ValueError("stale_support_target")


@dataclass(frozen=True, kw_only=True)
class AttributionSelector:
    """Pin an exact child within its owner using the existing ID value or natural key."""

    part: AttributionPart
    key: str
    digest: ContentHash
    attribute_id: AttributeId | None = None

    def __post_init__(self) -> None:
        """Reject positions and untyped keys."""
        if type(self.part) is not AttributionPart or type(self.digest) is not ContentHash:
            raise TypeError("invalid_support_target")
        TextValidation.require_text(value=self.key, field="Support target")
        if self.attribute_id is not None and (
            type(self.attribute_id) is not AttributeId
            or self.part is not AttributionPart.CONSTRAINT
        ):
            raise ValueError("invalid_support_owner")

    @classmethod
    def select(
        cls,
        *,
        body: DefinitionBody,
        part: AttributionPart,
        key: str,
        attribute_id: AttributeId | None = None,
    ) -> Self:
        """Capture a stable selector against the inspected body."""
        return cls(
            part=part,
            key=key,
            attribute_id=attribute_id,
            digest=AttributionIndex(body=body).target_digest(
                part=part, key=key, attribute_id=attribute_id
            ),
        )

    def check(self, *, body: DefinitionBody) -> None:
        """Require the same selected content under its original owner."""
        AttributionIndex(body=body).check(selector=self)
