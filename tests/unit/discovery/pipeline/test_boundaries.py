"""Refuse authority, executable payloads, silent loss and resource expansion."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError
from math import inf, nan
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk
from domain_kernel.discovery.application.policies.proposal_policy import ProposalPolicy
from tests.support.discovery.pipeline.conformance import closure, restriction
from tests.support.discovery.pipeline.fixtures import (
    CITATION,
    ISSUED,
    SCOPE,
    batch,
    propose,
    validate,
)

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.proposal_scope import ProposalScope

RULE = dk.RuleDefinition(statement="Require a purchase order.")
ITEM = propose("order", RULE)
ONE = batch(ITEM)
ANSWER = ONE.dispositions[0]
SH = "@prefix sh: <http://www.w3.org/ns/shacl#> . "
CORE = SH + "<urn:test> a sh:NodeShape ; sh:targetClass <urn:Order> ; sh:closed true ."


@pytest.mark.parametrize(
    ("language", "expression"),
    [
        (dk.ConstraintLanguage.TEXT, "Require one approval."),
        (dk.ConstraintLanguage.JSON_SCHEMA, '{"type":"string","maxLength":32}'),
        pytest.param(dk.ConstraintLanguage.SHACL, CORE, marks=pytest.mark.integration),
    ],
)
def test_pending_obligations(language: dk.ConstraintLanguage, expression: str) -> None:
    constraint = replace(restriction(expression), language=language)
    rule = replace(RULE, constraints=(constraint,))
    result = validate(batch(propose("rule", rule)))
    assert result.unsupported[0].path == ("proposals", 0, "content", "body", "constraints", 0)
    assert result.batch.proposals[0].content.body == rule


@pytest.mark.parametrize(
    ("language", "text"),
    [
        (dk.ConstraintLanguage.TEXT, "__import__('example')"),
        (dk.ConstraintLanguage.TEXT, "lambda record: True"),
        (dk.ConstraintLanguage.TEXT, "import os\nprint(0)"),
        (dk.ConstraintLanguage.JSON_SCHEMA, '{"$ref":"https://example.invalid/x"}'),
        (dk.ConstraintLanguage.JSON_SCHEMA, '{"properties":{"name":{"$ref":"file:/unknown"}}}'),
        (dk.ConstraintLanguage.JSON_SCHEMA, '{"minimum":NaN}'),
        (dk.ConstraintLanguage.JSON_SCHEMA, '{"minimum":1e9999}'),
        (dk.ConstraintLanguage.JSON_SCHEMA, '{"type":"string","type":"number"}'),
        (dk.ConstraintLanguage.JSON_SCHEMA, '{"eval":"return 1"}'),
        (dk.ConstraintLanguage.JSON_SCHEMA, "[" * 200 + "0" + "]" * 200),
        pytest.param(
            dk.ConstraintLanguage.SHACL,
            SH + '<urn:x> sh:sparql "not supported" .',
            marks=pytest.mark.integration,
        ),
        pytest.param(
            dk.ConstraintLanguage.SHACL,
            "<urn:x> <http://www.w3.org/2002/07/owl#imports> <urn:y> .",
            marks=pytest.mark.integration,
        ),
    ],
)
def test_inert_profile_refusal(language: dk.ConstraintLanguage, text: str) -> None:
    constraint = replace(restriction(text), language=language)
    item = propose("rule", replace(RULE, constraints=(constraint,)))
    with pytest.raises(dk.ProposalValidationError) as error:
        _ = validate(batch(ITEM, item))
    assert error.value.issue.path == ("proposals", 1, "content", "body", "constraints", 0)


def test_no_authority_or_callable() -> None:
    for name, value in (
        ("statement", print),
        ("verified", True),
        ("publish", True),
        ("kind", "rule"),
    ):
        body = replace(RULE)
        object.__setattr__(body, name, value)
        with pytest.raises(dk.ProposalValidationError):
            _ = validate(batch(propose("rule", body)))
    bad = replace(ITEM)
    object.__setattr__(
        bad,
        "support",
        dk.AuthoredOrigin(
            actor="buyer", at=datetime(2026, 1, 1, tzinfo=UTC), reason="Intent", intent=True
        ),
    )
    with pytest.raises(dk.ProposalValidationError):
        _ = validate(batch(bad))


@pytest.mark.parametrize("bad", [True, 1.0, 0, "1", float("inf")])
def test_exact_major_and_usage(bad: object) -> None:
    forged = replace(ONE)
    object.__setattr__(forged, "contract_major", bad)
    with pytest.raises(dk.ProposalValidationError):
        _ = validate(forged)


@pytest.mark.parametrize("seconds", [inf, -inf, nan, -0.5])
def test_nonfinite_usage(seconds: float) -> None:
    with pytest.raises(dk.ProposalValidationError):
        _ = validate(replace(ONE, reported=dk.ReportedUsage(elapsed_seconds=seconds)))


@pytest.mark.parametrize(
    "scope",
    [
        replace(SCOPE, descriptor=replace(SCOPE.descriptor, kinds=(dk.DefinitionKind.UNIT,))),
        replace(SCOPE, limits=dk.ProposalLimits(max_bytes=100)),
        replace(SCOPE, limits=dk.ProposalLimits(max_collection=1)),
        replace(SCOPE, limits=dk.ProposalLimits(max_proposals=1)),
    ],
)
def test_scope_limits(scope: ProposalScope) -> None:
    with pytest.raises(dk.ProposalValidationError):
        _ = validate(batch(ITEM, propose("rule", RULE)), scope=scope)


def test_complete_abstention_and_partial_conflict() -> None:
    abstain = dk.DiscoveryAnswer(
        question_id="q", status=dk.AnswerStatus.NO_ANSWER, reason="No policy."
    )
    assert validate(replace(ONE, proposals=(), dispositions=(abstain,))).support == ()
    gap = dk.DiscoveryGap(
        id="g", question_id="q", reason="Conflicting policies.", clarification="Which applies?"
    )
    answer = replace(ANSWER, status=dk.AnswerStatus.CONFLICT, gap_ids=("g",))
    partial = replace(ONE, gaps=(gap,), dispositions=(answer,), outcome=dk.ProposalOutcome.PARTIAL)
    assert validate(partial).batch == partial
    for invalid in (
        replace(ONE, dispositions=(abstain,)),
        replace(partial, gaps=()),
        replace(partial, outcome=dk.ProposalOutcome.COMPLETE),
        replace(ONE, dispositions=(replace(ANSWER, question_id="unknown"),)),
        replace(partial, dispositions=(replace(answer, reason=""),)),
    ):
        with pytest.raises(dk.ProposalValidationError):
            _ = validate(invalid)


def test_exact_ontology_only() -> None:
    selected = closure()
    allowed = replace(SCOPE, context=dk.DiscoveryContext(ontologies=(selected,)))
    body = dk.OntologyModuleDefinition(ontology=selected)
    value = batch(propose("units", body))
    assert validate(value, scope=allowed).batch == value
    changed = closure()
    object.__setattr__(changed.documents[0].document, "payload", b"unverified")
    for graph in (changed, closure("other")):
        with pytest.raises(dk.ProposalValidationError):
            _ = validate(batch(propose("units", replace(body, ontology=graph))), scope=allowed)
    with pytest.raises(dk.ProposalValidationError):
        _ = validate(value)


def test_reject_authoritative_entities_and_undeclared_fields() -> None:
    authoritative = dk.Definition(
        scope=dk.ModelScope(project_id=dk.ProjectId("project"), model_id=dk.ModelId("m")),
        id=dk.DefinitionId("authority"),
        revision=1,
        name="order",
        display_name="Order",
        body=RULE,
        meaning="Rule from another model.",
    )
    forged = replace(ONE)
    object.__setattr__(forged, "proposals", (authoritative,))
    with pytest.raises(dk.ProposalValidationError):
        _ = validate(forged)
    item = replace(ITEM)
    object.__setattr__(item, "content", authoritative)
    with pytest.raises(dk.ProposalValidationError):
        _ = validate(batch(item))
    item = replace(ITEM)
    object.__setattr__(item, "question_ids", ["q"])
    with pytest.raises(dk.ProposalValidationError):
        _ = validate(batch(item))
    owner = dk.Activity(name="check", inputs=(authoritative,))
    start = dk.Event(name="start", kind=dk.EventKind.START)
    end = dk.Event(name="end", kind=dk.EventKind.END)
    process = dk.ProcessDefinition(
        roles=(),
        activities=(owner,),
        events=(start, end),
        flows=(
            dk.Flow(name="begin", source=start, target=owner),
            dk.Flow(name="done", source=owner, target=end),
        ),
    )
    with pytest.raises(dk.ProposalValidationError) as error:
        _ = validate(batch(propose("process", process)))
    assert "activities" in error.value.issue.path


def test_reject_unknown_nested_values_and_free_text_code() -> None:
    class DerivedRule(dk.RuleDefinition):
        pass

    with pytest.raises(dk.ProposalValidationError):
        _ = validate(batch(propose("rule", DerivedRule(statement="Different semantics."))))
    with pytest.raises(dk.ProposalValidationError, match="unsafe_constraint"):
        _ = validate(batch(propose("rule", dk.RuleDefinition(statement="eval('1')"))))
    with pytest.raises(dk.ProposalValidationError):
        _ = validate(
            batch(propose("rule", replace(RULE, constraints=(restriction(), restriction()))))
        )


def test_wrong_role_and_unsupported_restrictions() -> None:
    sample = replace(ISSUED, source_role="observed_practice")
    with pytest.raises(dk.ProposalValidationError, match="unknown_witness"):
        _ = ProposalPolicy.validate(scope=SCOPE, batch=ONE, issued=(sample,), evidence=(CITATION,))
    scope = replace(
        SCOPE,
        manifest=replace(
            SCOPE.manifest,
            captures=(replace(SCOPE.manifest.captures[0], source_role="observed_practice"),),
        ),
    )
    field = dk.AttributeDefinition.string(name="number", required=True)
    concept = dk.ConceptDefinition(attributes=(field,))
    member = dk.ValueSetMember(
        code=dk.BusinessCode(value="A"),
        label=dk.LabelText(value="A"),
        meaning=dk.MeaningText(value="First."),
    )
    codes = dk.ValueSetDefinition(members=(member,), membership=dk.ValueSetMembership.CLOSED)
    for body in (
        concept,
        replace(concept, keys=(dk.KeyDefinition(name="unique", attributes=(field.id,)),)),
        codes,
    ):
        with pytest.raises(dk.ProposalValidationError, match="observed_restriction"):
            _ = ProposalPolicy.validate(
                scope=scope,
                batch=batch(propose("order", body)),
                issued=(sample,),
                evidence=(CITATION,),
            )
    opened = batch(propose("codes", replace(codes, membership=dk.ValueSetMembership.OPEN)))
    assert (
        ProposalPolicy.validate(
            scope=scope, batch=opened, issued=(sample,), evidence=(CITATION,)
        ).batch
        == opened
    )


@pytest.mark.parametrize(
    "statement",
    [
        "Import duties apply.",
        "Class A goods require review.",
        "An order (PO) needs approval.",
        "Raise a dispute when needed.",
        "Approve invoices; retain the receipt.",
        "order_total > 500 and approved",
    ],
)
def test_descriptive_rule_text_is_inert(statement: str) -> None:
    rule = dk.RuleDefinition(statement=statement)
    assert validate(batch(propose("rule", rule))).batch.proposals[0].content.body == rule


@pytest.mark.parametrize(
    "statement",
    [
        "if order:\n    approved = True",
        "for record in records:\n    pass",
        "import orders",
        "approved := True",
        "lambda x: x",
        "\nimport os\nprint(0)",
    ],
)
def test_python_statements_are_refused(statement: str) -> None:
    rule = dk.RuleDefinition(statement=statement)
    with pytest.raises(dk.ProposalValidationError, match="unsafe_constraint"):
        _ = validate(batch(propose("rule", rule)))


@pytest.mark.parametrize(
    "text",
    [
        '{"minimum":"no"}',
        '{"type":"impossible"}',
        '{"allOf":[]}',
        '{"required":false}',
        '{"maxItems":-5}',
        '{"multipleOf":0}',
        '{"properties":{"status":{"type":["string","string"]}}}',
        '{"uniqueItems":1}',
        '{"enum":[]}',
        '{"type":["integer",42]}',
    ],
)
def test_json_schema_keywords_are_typed(text: str) -> None:
    expression = replace(restriction(text), language=dk.ConstraintLanguage.JSON_SCHEMA)
    with pytest.raises(dk.ProposalValidationError, match="unsafe_constraint"):
        _ = validate(batch(propose("rule", replace(RULE, constraints=(expression,)))))


@pytest.mark.parametrize("error", [dk.UnsupportedCapabilityError, dk.MissingDependencyError])
def test_unavailable_parser_is_distinct_from_a_completed_check(
    monkeypatch: pytest.MonkeyPatch,
    error: type[dk.UnsupportedCapabilityError | dk.MissingDependencyError],
) -> None:
    def unavailable(**_arguments: object) -> None:
        raise error

    def absent(*, distribution_name: str) -> str:
        assert distribution_name == "rdflib"
        raise PackageNotFoundError(distribution_name)

    if error is dk.MissingDependencyError:
        monkeypatch.setattr("domain_kernel.modeling.infrastructure.rdflib_adapter.version", absent)
    else:
        monkeypatch.setattr(
            "domain_kernel.discovery.application.policies.proposal_constraint_policy.load_ontology",
            unavailable,
        )
    shape = replace(restriction(CORE), language=dk.ConstraintLanguage.SHACL)
    with pytest.raises(dk.ProposalValidationError, match="unsupported_constraint_profile"):
        _ = validate(batch(propose("rule", replace(RULE, constraints=(shape,)))))
