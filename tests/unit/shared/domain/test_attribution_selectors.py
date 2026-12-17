"""Exercise typed, stable child references and effective limitations."""

from dataclasses import replace

import pytest

import domain_kernel as dk
from tests.support.modeling.attribution import AUTHOR, approved, decision_body, process_body


def _constraint(expression: str) -> dk.ConstraintDefinition:
    return dk.ConstraintDefinition(
        id="precision",
        description="Precision policy.",
        language=dk.ConstraintLanguage.TEXT,
        expression=expression,
    )


def test_stale_foreign_duplicate_or_overlapping_references_are_rejected() -> None:
    attribute = dk.AttributeDefinition.decimal(
        name="amount", constraints=(_constraint("two digits"),)
    )
    other = dk.AttributeDefinition.decimal(name="total", constraints=(_constraint("one digit"),))
    body = dk.ConceptDefinition(attributes=(attribute, other))
    part = dk.AttributionPart.CONSTRAINT
    selected = dk.AttributionSelector.select(
        body=body, part=part, attribute_id=attribute.id, key="precision"
    )
    child = dk.AttributionException(selector=selected, origin=AUTHOR)
    field = dk.AttributionSelector.select(
        body=body, part=dk.AttributionPart.ATTRIBUTE, key=attribute.id.value
    )
    with pytest.raises(ValueError, match="duplicate_support_target"):
        _ = dk.ProposedSupport(
            origin=AUTHOR, exceptions=(child, replace(child, origin=replace(AUTHOR, actor="other")))
        )
    with pytest.raises(ValueError, match="overlapping_support_targets"):
        _ = dk.ProposedSupport(origin=AUTHOR, exceptions=(child, replace(child, selector=field)))
    with pytest.raises(ValueError, match="unknown_support_target"):
        _ = dk.AttributionSelector.select(body=body, part=part, key="0")
    with pytest.raises(ValueError, match="unknown_support_target"):
        _ = dk.AttributionSelector.select(
            body=body, part=part, key="precision", attribute_id=dk.AttributeId(value="elsewhere")
        )
    with pytest.raises(ValueError, match="stale_support_target"):
        replace(selected, attribute_id=other.id).check(body=body)
    changed = dk.RuleDefinition(statement="Precision.", constraints=(_constraint("two digits"),))
    rule = dk.AttributionSelector.select(body=changed, part=part, key="precision")
    with pytest.raises(ValueError, match="stale_support_target"):
        rule.check(body=replace(changed, constraints=(_constraint("three digits"),)))


def test_flow_selection_keeps_parent_limits_and_original_process_unchanged() -> None:
    process = process_body()
    target = dk.AttributionSelector.select(
        body=process, part=dk.AttributionPart.FLOW, key=process.flows[0].id.value
    )
    parent = dk.Qualification(kind=dk.QualificationKind.APPLICABILITY, clause="Domestic only")
    limit = dk.Qualification(kind=dk.QualificationKind.CONTESTED, clause="Weekend timing")
    proposal = dk.ProposedSupport(
        origin=AUTHOR,
        qualifications=(parent,),
        exceptions=(
            dk.AttributionException(
                selector=target, origin=replace(AUTHOR, actor="team"), qualifications=(limit,)
            ),
        ),
    )
    value = approved(process, proposal)
    assert value.support is not None
    assert value.support.effective_qualifications(selector=target) == (parent, limit)
    assert value.body == process
    assert process.flows[0].evidence == ()


def test_rule_condition_and_directional_bound_reuse_the_typed_body() -> None:
    table = decision_body()
    condition = dk.AttributionSelector.select(
        body=table,
        part=dk.AttributionPart.CONDITION,
        key=table.conditions[0].id.value,
    )
    rule = dk.AttributionSelector.select(
        body=table, part=dk.AttributionPart.RULE, key=table.rules[0].id
    )
    limit = dk.Qualification(kind=dk.QualificationKind.CONDITION, target=condition)
    proposal = dk.ProposedSupport(
        origin=AUTHOR,
        qualifications=(limit,),
        exceptions=(
            dk.AttributionException(selector=rule, origin=replace(AUTHOR, reason="Rule-specific.")),
        ),
    )
    value = approved(table, proposal)
    assert value.support is not None
    assert value.support.effective_qualifications(selector=rule) == (limit,)
    with pytest.raises(ValueError, match="conflicting_qualification"):
        _ = replace(limit, clause="Independent copy")
    relationship = dk.RelationshipDefinition(
        source_concept_id=dk.DefinitionId(value="one"),
        target_concept_id=dk.DefinitionId(value="two"),
        cardinality=dk.RelationshipCardinality.one_to_one(),
    )
    outgoing = dk.AttributionSelector.select(
        body=relationship, part=dk.AttributionPart.OUTGOING, key="minimum"
    )
    with pytest.raises(ValueError, match="stale_support_target"):
        replace(outgoing, part=dk.AttributionPart.INCOMING).check(body=relationship)
