"""Exercise typed, stable child references and effective limitations."""

from collections import Counter
from dataclasses import replace

import pytest

import domain_kernel as dk
from domain_kernel.shared.domain.validators.definition_support_validation import check_inventory
from tests.support.modeling.attribution import (
    AUTHOR,
    MEANING,
    SCOPE,
    approved,
    decision_body,
    evidence,
    process_body,
)


def _constraint(expression: str) -> dk.ConstraintDefinition:
    return dk.ConstraintDefinition(
        id="precision",
        description="Precision policy.",
        language=dk.ConstraintLanguage.TEXT,
        expression=expression,
    )


def _witnessed_support(
    selector: dk.AttributionSelector, citation: dk.Evidence
) -> dk.ProposedSupport:
    witness = dk.EvidenceWitness.cite(
        evidence=citation, meaning=MEANING, role=dk.WitnessRole.DIRECT, selector=selector
    )
    exception = dk.AttributionException(
        selector=selector,
        origin=dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED),
        evidence=(dk.WitnessGroup(witnesses=(witness,)),),
    )
    return dk.ProposedSupport(origin=AUTHOR, exceptions=(exception,))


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


def test_process_event_can_carry_attribution_but_cannot_supply_a_qualification() -> None:
    process = process_body()
    event = dk.AttributionSelector.select(
        body=process, part=dk.AttributionPart.EVENT, key=process.events[0].id.value
    )
    exception = dk.AttributionException(selector=event, origin=AUTHOR)
    value = approved(process, dk.ProposedSupport(origin=AUTHOR, exceptions=(exception,)))
    assert value.support is not None
    assert value.support.exceptions == (exception,)

    with pytest.raises(ValueError, match="invalid_qualification_target"):
        _ = dk.Qualification(kind=dk.QualificationKind.CONDITION, target=event)


def test_qualification_checks_the_constraint_under_its_owning_attribute() -> None:
    amount = dk.AttributeDefinition.decimal(name="amount", constraints=(_constraint("cents"),))
    body = dk.ConceptDefinition(attributes=(amount,))
    target = dk.AttributionSelector.select(
        body=body, part=dk.AttributionPart.CONSTRAINT, key="precision", attribute_id=amount.id
    )
    limit = dk.Qualification(kind=dk.QualificationKind.CONDITION, target=target)
    support = dk.ProposedSupport(origin=AUTHOR, qualifications=(limit,))
    assert approved(body, support).support is not None

    other = dk.AttributeDefinition.decimal(name="total", constraints=(_constraint("cents"),))
    with pytest.raises(ValueError, match="unknown_support_target"):
        _ = approved(dk.ConceptDefinition(attributes=(other,)), support)


def test_ambiguous_constraint_does_not_block_another_owner_or_attribute() -> None:
    amount = dk.AttributeDefinition.decimal(
        name="amount", constraints=(_constraint("cents"), _constraint("whole units"))
    )
    total = dk.AttributeDefinition.decimal(name="total", constraints=(_constraint("cents"),))
    body = dk.ConceptDefinition(attributes=(amount, total))
    part = dk.AttributionPart.CONSTRAINT

    field = dk.AttributionSelector.select(
        body=body, part=dk.AttributionPart.ATTRIBUTE, key=total.id.value
    )
    target = dk.AttributionSelector.select(
        body=body, part=part, key="precision", attribute_id=total.id
    )
    field.check(body=body)
    target.check(body=body)
    with pytest.raises(ValueError, match="ambiguous_support_target"):
        _ = dk.AttributionSelector.select(
            body=body, part=part, key="precision", attribute_id=amount.id
        )
    with pytest.raises(ValueError, match="unknown_support_target"):
        _ = dk.AttributionSelector.select(
            body=body, part=part, key="missing", attribute_id=amount.id
        )


def test_inventory_normalizes_each_rule_at_most_once_for_all_support_targets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    table = decision_body()
    rules = tuple(replace(table.rules[0], id=f"row-{index}") for index in range(8))
    table = replace(table, rules=rules, hit_policy=dk.HitPolicy.COLLECT)
    condition = dk.AttributionSelector.select(
        body=table, part=dk.AttributionPart.CONDITION, key=table.conditions[0].id.value
    )
    limit = dk.Qualification(kind=dk.QualificationKind.CONDITION, target=condition)
    exceptions = tuple(
        dk.AttributionException(
            selector=dk.AttributionSelector.select(
                body=table, part=dk.AttributionPart.RULE, key=rule.id
            ),
            origin=AUTHOR,
            qualifications=(limit,),
        )
        for rule in rules
    )
    support = dk.ProposedSupport(origin=AUTHOR, qualifications=(limit,), exceptions=exceptions)
    rebuilt: Counter[str] = Counter()
    validate = dk.DecisionRule.__post_init__

    def observe_rule(self: dk.DecisionRule) -> None:
        validate(self)
        rebuilt[self.id] += 1

    monkeypatch.setattr(dk.DecisionRule, "__post_init__", observe_rule)
    check_inventory(table, MEANING, support, evidence=(), project_id=SCOPE.project_id)

    assert rebuilt <= Counter(rule.id for rule in rules)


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


@pytest.mark.parametrize("direction", [dk.AttributionPart.OUTGOING, dk.AttributionPart.INCOMING])
@pytest.mark.parametrize("key", ["minimum", "maximum"])
def test_bound_witness_is_specific_to_the_ordered_endpoints(
    direction: dk.AttributionPart, key: str
) -> None:
    buyer, invoice = dk.DefinitionId(value="buyer"), dk.DefinitionId(value="invoice")
    body = dk.RelationshipDefinition(
        source_concept_id=buyer,
        target_concept_id=invoice,
        cardinality=dk.RelationshipCardinality.many_to_one(),
    )
    selector = dk.AttributionSelector.select(body=body, part=direction, key=key)
    citation = evidence("participation")
    proposal = _witnessed_support(selector, citation)
    reversed_body = replace(body, source_concept_id=invoice, target_concept_id=buyer)

    check_inventory(body, MEANING, proposal, evidence=(citation,), project_id=SCOPE.project_id)
    with pytest.raises(ValueError, match="stale_support_target"):
        check_inventory(
            reversed_body, MEANING, proposal, evidence=(citation,), project_id=SCOPE.project_id
        )
    other = dk.DefinitionId(value="supplier")
    with pytest.raises(ValueError, match="stale_support_target"):
        selector.check(body=replace(body, source_concept_id=other))
    with pytest.raises(ValueError, match="stale_support_target"):
        selector.check(body=replace(body, target_concept_id=other))


@pytest.mark.parametrize(
    "predicate",
    [
        dk.RelationTypeRef(vocabulary="staff", version="1", code="belongs_to"),
        dk.RelationTypeRef(vocabulary="staff", version="2", code="manages"),
        dk.RelationTypeRef(vocabulary="projects", version="1", code="manages"),
        None,
    ],
    ids=["code", "version", "vocabulary", "removed"],
)
def test_bound_witness_rejects_a_changed_predicate(predicate: dk.RelationTypeRef | None) -> None:
    body = dk.RelationshipDefinition(
        source_concept_id=dk.DefinitionId(value="employee"),
        target_concept_id=dk.DefinitionId(value="department"),
        relation_type=dk.RelationTypeRef(vocabulary="staff", version="1", code="manages"),
        cardinality=dk.RelationshipCardinality.many_to_one(),
    )
    selector = dk.AttributionSelector.select(
        body=body, part=dk.AttributionPart.OUTGOING, key="maximum"
    )
    citation = evidence("management")
    proposal = _witnessed_support(selector, citation)
    changed = replace(body, relation_type=predicate)

    check_inventory(body, MEANING, proposal, evidence=(citation,), project_id=SCOPE.project_id)
    with pytest.raises(ValueError, match="stale_support_target"):
        check_inventory(
            changed, MEANING, proposal, evidence=(citation,), project_id=SCOPE.project_id
        )


@pytest.mark.parametrize("binding", ["condition", "input", "output"])
def test_rule_witness_rejects_a_redefined_local_binding(binding: str) -> None:
    table = decision_body()
    selector = dk.AttributionSelector.select(
        body=table, part=dk.AttributionPart.RULE, key=table.rules[0].id
    )
    citation = evidence("tax")
    proposal = _witnessed_support(selector, citation)
    domestic, estimated = table.conditions
    foreign = dk.Condition.restore(
        id=domestic.id,
        name=domestic.name,
        display_name=domestic.display_name,
        description=domestic.description,
        expression="foreign",
        input_ids=domestic.input_ids,
        evidence=(),
    )
    other = dk.DefinitionId(value="other")
    changed = {
        "condition": replace(table, conditions=(foreign, estimated)),
        "input": replace(table, inputs=(replace(table.inputs[0], definition_id=other),)),
        "output": replace(table, outputs=(replace(table.outputs[0], definition_id=other),)),
    }[binding]

    check_inventory(table, MEANING, proposal, evidence=(citation,), project_id=SCOPE.project_id)
    with pytest.raises(ValueError, match="stale_support_target"):
        check_inventory(
            changed, MEANING, proposal, evidence=(citation,), project_id=SCOPE.project_id
        )


def test_rule_selector_ignores_unreferenced_symbols_and_binding_order() -> None:
    table = decision_body()
    extra = replace(table.outputs[0], id="duty", name="Duty")
    rule = replace(
        table.rules[0],
        output_values=(*table.rules[0].output_values, ("duty", dk.DecisionValue(value=True))),
    )
    table = replace(table, outputs=(*table.outputs, extra), rules=(rule,))
    selector = dk.AttributionSelector.select(body=table, part=dk.AttributionPart.RULE, key=rule.id)
    reordered = replace(
        rule, condition_ids=rule.condition_ids[::-1], output_values=rule.output_values[::-1]
    )
    unused = dk.Condition(name="unused", description="Not in the rule.", expression="unused")

    selector.check(
        body=replace(
            table,
            rules=(reordered,),
            inputs=(*table.inputs, replace(table.inputs[0], id="unused")),
            conditions=(*table.conditions[::-1], unused),
            outputs=table.outputs[::-1],
        )
    )


@pytest.mark.parametrize(
    ("direction", "cardinality"),
    [
        (dk.AttributionPart.OUTGOING, dk.RelationshipCardinality.one_to_many()),
        (dk.AttributionPart.INCOMING, dk.RelationshipCardinality.many_to_one()),
    ],
    ids=["outgoing", "incoming"],
)
def test_unbounded_maximum_accepts_attribution_until_a_limit_is_set(
    direction: dk.AttributionPart, cardinality: dk.RelationshipCardinality
) -> None:
    relationship = dk.RelationshipDefinition(
        source_concept_id=dk.DefinitionId(value="one"),
        target_concept_id=dk.DefinitionId(value="two"),
        cardinality=cardinality,
    )
    maximum = dk.AttributionSelector.select(body=relationship, part=direction, key="maximum")
    exception = dk.AttributionException(selector=maximum, origin=replace(AUTHOR, actor="owner"))
    limit = dk.Qualification(kind=dk.QualificationKind.APPLICABILITY, target=maximum)
    proposal = dk.ProposedSupport(origin=AUTHOR, qualifications=(limit,), exceptions=(exception,))

    value = approved(relationship, proposal)

    assert value.support is not None
    assert value.support.exceptions == (exception,)
    assert value.support.qualifications == (limit,)
    maximum.check(body=replace(relationship, cardinality=dk.RelationshipCardinality.many_to_many()))
    required = dk.CardinalityBounds(minimum=dk.Count(value=1), maximum=None)
    both_required = dk.RelationshipCardinality(outgoing=required, incoming=required)
    maximum.check(body=replace(relationship, cardinality=both_required))
    minimum = dk.AttributionSelector.select(body=relationship, part=direction, key="minimum")
    minimum.check(body=replace(relationship, cardinality=dk.RelationshipCardinality.one_to_one()))
    with pytest.raises(ValueError, match="stale_support_target"):
        maximum.check(
            body=replace(relationship, cardinality=dk.RelationshipCardinality.one_to_one())
        )
    with pytest.raises(ValueError, match="unknown_support_target"):
        _ = dk.AttributionSelector.select(body=relationship, part=direction, key="unknown")


def test_selected_condition_follows_its_declared_input() -> None:
    table = decision_body()
    selector = dk.AttributionSelector.select(
        body=table, part=dk.AttributionPart.CONDITION, key=table.conditions[0].id.value
    )
    selector.check(
        body=replace(table, inputs=(*table.inputs, replace(table.inputs[0], id="extra")))
    )
    rebound = replace(table.inputs[0], definition_id=dk.DefinitionId("weight"))
    with pytest.raises(ValueError, match="stale_support_target"):
        selector.check(body=replace(table, inputs=(rebound,)))


def test_selected_conditional_flow_follows_its_guard() -> None:
    start = dk.Event(name="start", kind=dk.EventKind.START)
    check = dk.Activity(name="check")
    end = dk.Event(name="finish", kind=dk.EventKind.END)
    split = dk.Gateway(
        name="route", direction=dk.GatewayDirection.SPLIT, kind=dk.GatewayKind.EXCLUSIVE
    )
    guard = dk.Condition(name="high", description="Price threshold", expression="price > 100")
    branch = dk.Flow(
        name="manual", source=split, target=check, kind=dk.FlowKind.CONDITIONAL, condition=guard.id
    )
    process = dk.ProcessDefinition(
        activities=(check,),
        roles=(),
        events=(start, end),
        gateways=(split,),
        conditions=(guard,),
        flows=(
            dk.Flow(name="begin", source=start, target=split),
            branch,
            dk.Flow(name="otherwise", source=split, target=end, kind=dk.FlowKind.DEFAULT),
            dk.Flow(name="done", source=check, target=end),
        ),
    )
    selector = dk.AttributionSelector.select(
        body=process, part=dk.AttributionPart.FLOW, key=branch.id.value
    )
    selector.check(body=replace(process, flows=process.flows[::-1]))
    changed = dk.Condition.restore(
        id=guard.id,
        name=guard.name,
        display_name=guard.display_name,
        description=guard.description,
        expression="price > 200",
        input_ids=(),
        evidence=(),
    )
    with pytest.raises(ValueError, match="stale_support_target"):
        selector.check(body=replace(process, conditions=(changed,)))


def test_key_and_constraint_follow_the_type_of_their_owned_field() -> None:
    field = dk.AttributeDefinition.string(
        name="code", required=True, constraints=(_constraint("two digits"),)
    )
    key = dk.KeyDefinition(name="lookup", attributes=(field.id,))
    body = dk.ConceptDefinition(attributes=(field,), keys=(key,))
    changed = field.with_value_type(value_type=dk.ScalarValueType(data_type=dk.DataType.INTEGER))
    for selector in (
        dk.AttributionSelector.select(body=body, part=dk.AttributionPart.KEY, key=key.id.value),
        dk.AttributionSelector.select(
            body=body, part=dk.AttributionPart.CONSTRAINT, attribute_id=field.id, key="precision"
        ),
    ):
        selector.check(
            body=replace(body, attributes=(field, dk.AttributeDefinition.string(name="extra")))
        )
        with pytest.raises(ValueError, match="stale_support_target"):
            selector.check(body=replace(body, attributes=(changed,)))


def test_activity_and_flow_follow_only_their_local_participants() -> None:
    start = dk.Event(name="start", kind=dk.EventKind.START)
    end = dk.Event(name="finish", kind=dk.EventKind.END)
    role = dk.Role(name="owner", meaning="Invoice approver.")
    task = dk.Activity(name="process", roles=(role.id,), inputs=(dk.DefinitionId("invoice"),))
    link = dk.Flow(name="begin", source=start.id, target=task.id)
    process = dk.ProcessDefinition(
        roles=(role,),
        activities=(task,),
        events=(start, end),
        flows=(link, dk.Flow(name="done", source=task.id, target=end.id)),
    )
    actor = dk.Role.restore(
        id=role.id,
        name=role.name,
        display_name=role.display_name,
        meaning="Invoice auditor.",
        evidence=(),
    )
    endpoint = dk.Activity.restore(
        id=task.id,
        name=task.name,
        display_name=task.display_name,
        role_ids=task.role_ids,
        input_ids=(dk.DefinitionId("order"),),
        output_ids=(),
        decision_id=None,
        evidence=(),
    )
    for part, key in (
        (dk.AttributionPart.ACTIVITY, task.id.value),
        (dk.AttributionPart.FLOW, link.id.value),
    ):
        selector = dk.AttributionSelector.select(body=process, part=part, key=key)
        selector.check(
            body=replace(process, roles=(role, dk.Role(name="auditor", meaning="Checks.")))
        )
        with pytest.raises(ValueError, match="stale_support_target"):
            selector.check(body=replace(process, roles=(actor,)))
        with pytest.raises(ValueError, match="stale_support_target"):
            selector.check(body=replace(process, activities=(endpoint,)))
