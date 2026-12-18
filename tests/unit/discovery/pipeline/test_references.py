"""Generate permutations and challenge the ownership of independently constructed tokens."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import domain_kernel as dk
from domain_kernel.discovery.application.policies.proposal_context_policy import (
    ProposalContextPolicy,
)
from tests.support.discovery.pipeline.conformance import closure, connected, inventory
from tests.support.discovery.pipeline.fixtures import SCOPE, batch, local, propose, validate

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.proposal_scope import ProposalScope

SAMPLE, ROWS = inventory()
ORIGINAL = connected(ROWS)
OTHER = replace(
    SCOPE, manifest=replace(SCOPE.manifest, invocation_id=dk.StrategyInvocationId("two"))
)


@given(
    st.permutations(tuple(range(len(ROWS)))),
    st.permutations((0, 1, 2)),
    st.integers(min_value=0, max_value=1),
)
@settings(max_examples=28, deadline=None)
def test_declaration_order(order: list[int], fields: list[int], reverse: int) -> None:
    proposals = list(ORIGINAL.proposals)
    item = proposals[0]
    concept = item.content.body
    assert isinstance(concept, dk.ConceptDefinition)
    revised = replace(concept, attributes=tuple(concept.attributes[i] for i in fields))
    proposals[0] = replace(item, content=replace(item.content, body=revised))
    if reverse:
        process = proposals[7].content.body
        assert isinstance(process, dk.ProcessDefinition)
        proposals[7] = propose(
            "workflow",
            replace(
                process,
                flows=tuple(reversed(process.flows)),
                events=tuple(reversed(process.events)),
            ),
        )
    result = validate(batch(*(proposals[i] for i in order)), scope=SAMPLE)
    previous = validate(ORIGINAL, scope=SAMPLE)
    assert result.members == previous.members
    assert result.reference_digest == previous.reference_digest


def test_ordered_decision_rows_remain_distinct() -> None:
    items = list(ORIGINAL.proposals)
    decision = items[8].content.body
    assert isinstance(decision, dk.BusinessDecisionDefinition)
    items[8] = propose("route", replace(decision, rules=tuple(reversed(decision.rules))))
    changed = validate(batch(*items), scope=SAMPLE)
    assert changed.reference_digest != validate(ORIGINAL, scope=SAMPLE).reference_digest


def _reference(target: dk.DefinitionReference) -> dk.DefinitionProposal:
    field = dk.AttributeDefinition.reference(name="target", target=target)
    return propose("link", dk.ConceptDefinition(attributes=(field,)))


@given(st.from_regex(r"[a-z]{1,14}", fullmatch=True).filter(lambda key: key != "link"))
@settings(max_examples=36, deadline=None)
def test_generated_invocation_references(key: str) -> None:
    item = propose(key, dk.ConceptDefinition())
    value = batch(_reference(local(key)), item)
    assert validate(value).batch == value
    for target in (dk.DefinitionId(key), local(key, scope=OTHER), local(key + "_unknown")):
        with pytest.raises(dk.ProposalValidationError, match="unresolved"):
            _ = validate(batch(_reference(target), item))


@given(st.from_regex(r"[a-z]{1,12}", fullmatch=True))
@settings(max_examples=30, deadline=None)
def test_generated_cross_owner(key: str) -> None:
    own = dk.AttributeDefinition.string(name="number", required=True)
    foreign = dk.AttributeDefinition.string(name=key, required=True)
    one = dk.KeyDefinition(name="identity", attributes=(own.id,))
    body = dk.ConceptDefinition(attributes=(own,), keys=(one,))
    second = propose("other", dk.ConceptDefinition(attributes=(foreign,)))
    object.__setattr__(one, "attributes", (foreign.id,))
    with pytest.raises(dk.ProposalValidationError) as error:
        _ = validate(batch(second, propose("order", body)))
    assert error.value.issue.path[:2] == ("proposals", 1)


PIN = dk.PinnedDefinitionReference(
    model=dk.ModelVersion(
        scope=dk.ModelScope(project_id=dk.ProjectId("project"), model_id=dk.ModelId("vendor")),
        version="2",
        content_hash=SCOPE.manifest.digest,
    ),
    definition_id=dk.DefinitionId("actor"),
    definition_revision=2,
)
HOST = dk.DefinitionId("authoritative")
PACK = dk.ReferenceDefinitionId("sku")
PACK_PIN = dk.ReferencePackPin(key="approved", version="2", content_hash=SCOPE.manifest.digest)


def _context(
    reference: dk.DefinitionReference, content: dk.AuthoredContent | None = None
) -> dk.ContextDefinition:
    return dk.ContextDefinition(
        reference=reference,
        revision=2,
        content=content or propose("source", dk.ConceptDefinition()).content,
    )


def _alias(scope: ProposalScope) -> dk.DefinitionReference:
    return ProposalContextPolicy.project(scope=scope).definitions[0].reference


def test_context_alias_and_exact_pins() -> None:
    context = dk.DiscoveryContext(
        definitions=(_context(HOST), _context(PIN), _context(PACK)), reference_pack=PACK_PIN
    )
    scope = replace(SCOPE, context=context)
    alias = _alias(scope)
    assert alias != HOST
    for reference in (alias, PIN, PACK):
        value = batch(_reference(reference))
        assert validate(value, scope=scope).batch == value
    foreign = _alias(replace(OTHER, context=context))
    for stale in (
        HOST,
        foreign,
        dk.ReferenceDefinitionId("other"),
        replace(PIN, definition_revision=1),
        replace(PIN, model=replace(PIN.model, version="1")),
    ):
        with pytest.raises(dk.ProposalValidationError):
            _ = validate(batch(_reference(stale)), scope=scope)
    with pytest.raises(dk.ProposalValidationError):
        _ = _alias(replace(scope, context=replace(context, reference_pack=None)))


@pytest.mark.parametrize("source", ["local", "alias", "pack", "pin", "dependency"])
@pytest.mark.parametrize(
    ("membership", "code", "valid"),
    [
        (dk.ValueSetMembership.CLOSED, "issued", True),
        (dk.ValueSetMembership.CLOSED, "isssued", False),
        (dk.ValueSetMembership.CLOSED, "Issued", False),
        (dk.ValueSetMembership.OPEN, "pending", True),
        (dk.ValueSetMembership.OPEN, 1, False),
    ],
)
def test_vocabulary_trigger(
    source: str, membership: dk.ValueSetMembership, code: str | int, *, valid: bool
) -> None:
    member = dk.ValueSetMember(
        code=dk.BusinessCode(value="issued"),
        label=dk.LabelText(value="Issued"),
        meaning=dk.MeaningText(value="Sent to a vendor."),
    )
    vocabulary = dk.ValueSetDefinition(membership=membership, members=(member,))
    codes = propose("statuses", vocabulary)
    scope = SCOPE
    focus: dk.DefinitionReference = local("order")
    target: dk.DefinitionReference = local("statuses")
    items: list[dk.DefinitionProposal] = []
    if source == "local":
        items.append(codes)
    elif source == "dependency":
        focus = PIN
    else:
        ref = {"alias": HOST, "pack": PACK, "pin": PIN}[source]
        context = dk.DiscoveryContext(
            definitions=(_context(ref, codes.content),),
            reference_pack=PACK_PIN if source == "pack" else None,
        )
        scope = replace(SCOPE, context=context)
        target = _alias(scope)
    status = dk.AttributeDefinition.value_set(name="status", value_set=target)
    order = propose("order", dk.ConceptDefinition(attributes=(status,)))
    if source == "dependency":
        # A local declaration with the same ID must not shadow the dependency's vocabulary.
        pin = replace(PIN, definition_id=local("statuses"))
        context = dk.DiscoveryContext(
            definitions=(_context(PIN, order.content), _context(pin, codes.content))
        )
        scope = replace(SCOPE, context=context)
        other = replace(member, code=dk.BusinessCode(value="isssued"))
        items.append(propose("statuses", replace(vocabulary, members=(other,))))
    else:
        items.append(order)
    relation = dk.RelationshipDefinition(
        source_concept_id=focus,
        target_concept_id=focus,
        cardinality=dk.RelationshipCardinality.many_to_one(),
    )
    rule = dk.RuleDefinition(
        statement="Issued orders require a parent.",
        cardinality=dk.CardinalityRule(
            focus=focus,
            relationship=local("parent"),
            minimum=dk.Count(value=1),
            when=dk.AttributeEquals(attribute=status.id, value=code),
        ),
    )
    value = batch(propose("requires", rule), propose("parent", relation), *items)
    if valid:
        assert validate(value, scope=scope).batch == value
    else:
        with pytest.raises(dk.ProposalValidationError, match="invalid_rule_binding") as error:
            _ = validate(value, scope=scope)
        assert error.value.issue.path[:2] == ("proposals", 0)


def test_dependency_cycle_and_conflicting_revisions() -> None:
    other = replace(
        PIN, model=replace(PIN.model, scope=replace(PIN.model.scope, model_id=dk.ModelId("orders")))
    )
    for entries in (
        (_context(PIN, _reference(other).content), _context(other, _reference(PIN).content)),
        (_context(PIN), _context(replace(PIN, model=replace(PIN.model, version="1")))),
        (_context(PIN), _context(replace(PIN, definition_revision=3))),
        (_context(PIN), _context(PIN)),
    ):
        with pytest.raises(dk.ProposalValidationError):
            _ = _alias(replace(SCOPE, context=dk.DiscoveryContext(definitions=entries)))


def test_rule_and_predicate_alternatives() -> None:
    items = list(ORIGINAL.proposals)
    check = items[6].content.body
    assert isinstance(check, dk.AcceptanceCheckDefinition)
    rule = items[5].content.body
    assert isinstance(rule, dk.RuleDefinition)
    assert rule.cardinality is not None
    condition = replace(rule.cardinality, when=None, applicable_class=local("order"))
    items[5] = propose("require", replace(rule, cardinality=condition))
    distinct = dk.DistinctDefinitionsCheck(left=local("order"), right=local("mass"))
    for predicate in (distinct, dk.ManualCriterion()):
        items[6] = propose("inspect", replace(check, predicate=predicate))
        assert validate(batch(*items), scope=SAMPLE).unsupported
    for invalid in (replace(distinct, left=local("no")), replace(distinct, right=local("no"))):
        items[6] = propose("inspect", replace(check, predicate=invalid))
        with pytest.raises(dk.ProposalValidationError):
            _ = validate(batch(*items), scope=SAMPLE)
    items[6] = ORIGINAL.proposals[6]
    items[5] = propose(
        "require", replace(rule, cardinality=replace(condition, applicable_class=local("mass")))
    )
    with pytest.raises(dk.ProposalValidationError):
        _ = validate(batch(*items), scope=SAMPLE)


def test_exact_owned_selector_and_qualification() -> None:
    item = ORIGINAL.proposals[0]
    body = item.content.body
    assert isinstance(body, dk.ConceptDefinition)
    target = dk.AttributionSelector.select(
        body=body,
        part=dk.AttributionPart.CONSTRAINT,
        key="digits",
        attribute_id=body.attributes[0].id,
    )
    exception = replace(
        item.support,
        selector=target,
        qualifications=(replace(item.support.qualifications[0], clause=None, target=target),),
    )
    original = replace(item, exceptions=(exception,))
    accepted = validate(batch(original, *ORIGINAL.proposals[1:]), scope=SAMPLE)
    assert accepted.support[0].exceptions[0].selector == target
    for invalid in (
        replace(target, attribute_id=body.attributes[1].id),
        replace(target, key="unknown"),
        replace(target, digest=SCOPE.manifest.digest),
    ):
        for detached in (
            replace(exception, selector=invalid),
            replace(
                exception, qualifications=(replace(exception.qualifications[0], target=invalid),)
            ),
        ):
            with pytest.raises(dk.ProposalValidationError):
                _ = validate(
                    batch(replace(item, exceptions=(detached,)), *ORIGINAL.proposals[1:]),
                    scope=SAMPLE,
                )


def test_cycle_diagnostic_names_a_member_of_the_cycle() -> None:
    first = propose(
        "first",
        dk.StructuredValueDefinition(attributes=(dk.AttributeDefinition.string(name="text"),)),
    )
    nested = dk.AttributeDefinition(
        name="nested", value_type=dk.StructuredValueType(structure=local("cycle"))
    )
    cycle = propose("cycle", dk.StructuredValueDefinition(attributes=(nested,)))
    with pytest.raises(dk.ProposalValidationError, match="cyclic_structured_embedding") as error:
        _ = validate(batch(first, cycle))
    assert error.value.issue.path[:2] == ("proposals", 1)


def test_constructor_id_collisions_and_cross_owner_process_edges() -> None:
    field = dk.AttributeDefinition.string(name="text")
    concept = dk.ConceptDefinition(attributes=(field,))
    result = validate(batch(propose("one", concept), propose("two", concept)))
    assert {m.owner for m in result.members if m.key == field.id.value} == {
        local("one"),
        local("two"),
    }
    duplicate = replace(concept)
    object.__setattr__(duplicate, "attributes", (field, field))
    with pytest.raises(dk.ProposalValidationError):
        _ = validate(batch(propose("one", duplicate)))
    items = list(ORIGINAL.proposals)
    workflow = items[7].content.body
    assert isinstance(workflow, dk.ProcessDefinition)
    edge = dk.Flow(name="changed", source=workflow.events[0], target=workflow.activities[0])
    invalid = replace(workflow, flows=(edge, *workflow.flows[1:]))
    object.__setattr__(edge, "target_id", dk.ActivityId("foreign"))
    items[7] = propose("workflow", invalid)
    with pytest.raises(dk.ProposalValidationError) as error:
        _ = validate(batch(*items), scope=SAMPLE)
    assert error.value.issue.path[:2] == ("proposals", 7)


def test_qualification_support_does_not_transfer_between_decisions() -> None:
    items = list(ORIGINAL.proposals)
    row = items[8].content.body
    assert isinstance(row, dk.BusinessDecisionDefinition)
    invalid = replace(row, rules=(replace(row.rules[0]), row.rules[1]))
    object.__setattr__(invalid.rules[0], "condition_ids", (dk.ConditionId("foreign"),))
    items[8] = propose("route", invalid)
    with pytest.raises(dk.ProposalValidationError) as error:
        _ = validate(batch(*items), scope=SAMPLE)
    assert error.value.issue.path[:2] == ("proposals", 8)


def test_conflicting_definition_revisions_in_both_orders() -> None:
    newer = _context(PIN)
    older = replace(newer, reference=replace(PIN, definition_revision=1), revision=1)
    for entries in ((newer, older), (older, newer)):
        with pytest.raises(dk.ProposalValidationError, match="invalid_discovery_context"):
            _ = _alias(replace(SCOPE, context=dk.DiscoveryContext(definitions=entries)))


def test_process_and_decision_can_share_a_guard_with_declared_symbols() -> None:
    workflow = ROWS[7].valid
    decision = ROWS[8].valid
    assert isinstance(workflow, dk.ProcessDefinition)
    assert isinstance(decision, dk.BusinessDecisionDefinition)
    for guard in (
        decision.conditions[0],
        dk.Condition(
            name="alien", expression="missing", description="unissued", input_ids=("unissued",)
        ),
    ):
        flows = tuple(
            dk.Flow(
                name=f.name, source=f.source_id, target=f.target_id, kind=f.kind, condition=guard
            )
            if f.condition_id
            else f
            for f in workflow.flows
        )
        revised = replace(workflow, conditions=(guard,), flows=flows)
        rows = (*ROWS[:7], replace(ROWS[7], valid=revised), *ROWS[8:])
        if guard == decision.conditions[0]:
            result = validate(connected(rows), scope=SAMPLE)
            assert {m.owner for m in result.members if m.key == guard.id.value} == {
                local("route"),
                local("workflow"),
            }
        else:
            with pytest.raises(dk.ProposalValidationError, match="condition"):
                _ = validate(connected(rows), scope=SAMPLE)


def test_direct_value_set_ontology_alternative() -> None:
    codes = ROWS[3].valid
    assert isinstance(codes, dk.ValueSetDefinition)
    member = replace(
        codes.members[0],
        unit=None,
        ontology_term=SAMPLE.context.ontologies[0].documents[0].terms[0],
    )
    positive = propose("codes", replace(codes, members=(member,)))
    assert validate(batch(positive), scope=SAMPLE).batch == batch(positive)
    invalid = replace(member, ontology_term=closure("mile").documents[0].terms[0])
    with pytest.raises(dk.ProposalValidationError, match="ontology_term_missing"):
        _ = validate(batch(propose("codes", replace(codes, members=(invalid,)))), scope=SAMPLE)
