"""Review and port a process and decision table through the public SDK."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from domain_kernel import (
    AcceptChanges,
    Activity,
    BusinessDecisionDefinition,
    Client,
    Compatibility,
    Condition,
    DataType,
    DecisionInput,
    DecisionOutput,
    DecisionRule,
    DecisionValue,
    DefinitionKindMismatchError,
    DomainModelBuilder,
    DomainModelBundle,
    Event,
    EventKind,
    Flow,
    FlowKind,
    Gateway,
    GatewayDirection,
    GatewayKind,
    ModelKind,
    ProcessPartNotFoundError,
    Role,
)
from tests.support.modeling.attribution import AUTHOR

if TYPE_CHECKING:
    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def test_reviewed_process_retains_typed_edges_and_decision_literals(
    database_backend: DatabaseBackend,
) -> None:
    project = await Client(actor="author", config=database_backend.config).create_project(
        name="recruitment",
    )
    model = await project.create_model(
        kind=ModelKind.OBSERVED,
        name="observed",
        description="Reviewed recruitment decisions.",
    )
    builder = DomainModelBuilder(authorship=AUTHOR, model_info=model.info)
    meaning = builder.add_concept(name="assessment", meaning="An inspected recruitment assessment.")
    significant = Condition(
        name="significant",
        description="A reviewer records a significant risk.",
        expression="risk_recorded",
        input_ids=["risk_recorded"],
    )
    values = (
        ("risk", DecisionValue(value=True)),
        ("score", DecisionValue(value=Decimal("12.30"))),
        ("review-date", DecisionValue(value=date(2024, 7, 12))),
        ("reviewed-at", DecisionValue(value=datetime(2024, 7, 12, 14, tzinfo=UTC))),
    )
    decision = builder.add_definition(
        name="classification",
        meaning="Describe the review outcome after classification.",
        body=BusinessDecisionDefinition(
            inputs=[
                DecisionInput(
                    id="risk_recorded",
                    name="Risk recorded",
                    definition_id=meaning,
                    data_type=DataType.BOOLEAN,
                )
            ],
            outputs=[
                DecisionOutput(id=key, name=key, definition_id=meaning, data_type=value.data_type)
                for key, value in values
            ],
            conditions=[significant],
            rules=[
                DecisionRule(id="qualified", condition_ids=[significant.id], output_values=values)
            ],
        ),
    )
    reviewer = Role(name="reviewer", meaning="Inspect the current risk assessment.")
    start = Event(name="received", kind=EventKind.START)
    task = Activity(
        name="classification-review", roles=[reviewer], inputs=[meaning], decision=decision
    )
    split = Gateway(name="risk-path", kind=GatewayKind.EXCLUSIVE, direction=GatewayDirection.SPLIT)
    end = Event(name="reviewed", kind=EventKind.END)
    _ = builder.add_process(
        name="risk-management",
        meaning="Describe review of recruitment risks.",
        roles=[reviewer],
        activities=[task],
        gateways=[split],
        events=[start, end],
        conditions=[significant],
        flows=[
            Flow(name="begin", source=start, target=task),
            Flow(name="consider", source=task, target=split),
            Flow(
                name="review-again",
                source=split,
                target=task,
                kind=FlowKind.CONDITIONAL,
                condition=significant,
            ),
            Flow(name="record-result", source=split, target=end, kind=FlowKind.DEFAULT),
        ],
    )
    plan = builder.build_change_plan(reason="Describe the assessment process and decision.")
    case = await model.propose_change_plan(plan=plan)
    _ = await model.record_decision(case=case, decision=AcceptChanges(reason=plan.reason))
    inspected = await model.get_process(name="risk-management")
    inspected_decision = await model.get_definition(definition_id=decision)
    assert isinstance(inspected_decision.body, BusinessDecisionDefinition)
    assert inspected_decision.body.conditions == (significant,)
    [decision_rule] = inspected_decision.body.rules
    assert decision_rule.condition_ids == (significant.id,)
    assert decision_rule.output_values == values
    assert await model.get_definition(name="risk-management") == inspected
    with pytest.raises(DefinitionKindMismatchError):
        _ = await model.get_process(name="assessment")
    with pytest.raises(ProcessPartNotFoundError):
        _ = inspected.get_event(name="missing")
    prepared = await model.prepare_publication()
    bundle = await model.publish(
        publication=prepared,
        version="1.0.0",
        reason="Release the descriptive model.",
    )
    wire = bundle.serialize()
    assert f'"source_id":"{start.id.value}"'.encode() in wire
    assert b'"lexical_value":"12.3"' in wire
    reopened = DomainModelBundle.deserialize(payload=wire)
    assert reopened == bundle
    [published_decision] = [item for item in reopened.content.definitions if item.id == decision]
    # Wire 2.0 orders named outputs by key while preserving the sequence of rules.
    canonical_rule = replace(decision_rule, output_values=sorted(values, key=lambda pair: pair[0]))
    assert published_decision.body == replace(inspected_decision.body, rules=(canonical_rule,))
    restored = reopened.get_process(process_id=inspected.id)
    assert restored == replace(inspected, rationale=None)
    assert restored.get_flow(name="begin").source_id == start.id
    activity = restored.get_activity(activity_id=task.id)
    assert activity.decision_id == decision
    assert not activity.referenced_definitions
    assert not activity.referenced_roles
    assert restored.get_condition(name="significant").id == significant.id

    unchanged = await model.prepare_publication()
    assert unchanged.changes.changes == ()
    assert unchanged.changes.compatibility is Compatibility.COMPATIBLE
    assert await model.diff(before=reopened, after=unchanged.candidate) == unchanged.changes
