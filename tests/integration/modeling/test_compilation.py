"""Capture, validate and reload a fixed candidate using the public SDK."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from domain_kernel import (
    AcceptChanges,
    AuditAction,
    Client,
    ClientConfiguration,
    ConceptDefinition,
    DomainModelBuilder,
    MeaningText,
    ModelKind,
    StaleStateError,
)
from domain_kernel.shared.domain.enums.check_outcome import CheckOutcome
from domain_kernel.shared.domain.enums.check_requirement import CheckRequirement
from domain_kernel.shared.domain.value_objects.acceptance_check_definition import (
    AcceptanceCheckDefinition,
)
from domain_kernel.shared.domain.value_objects.distinct_definitions_check import (
    DistinctDefinitionsCheck,
)
from domain_kernel.shared.domain.value_objects.manual_criterion import ManualCriterion
from tests.support.modeling.attribution import AUTHOR

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def test_compiled_candidates_are_deterministic_and_exactly_reloaded(tmp_path: Path) -> None:
    config = ClientConfiguration(base_dir=tmp_path)
    project = await Client(actor="author", config=config).create_project(name="recruitment")
    model = await project.create_model(
        name="observed",
        kind=ModelKind.OBSERVED,
        description="Existing model.",
    )
    builder = DomainModelBuilder(model_info=model.info, authorship=AUTHOR)
    provider = builder.add_concept(name="provider", meaning="A business provider.")
    deployer = builder.add_concept(name="deployer", meaning="A business deployer.")
    _ = builder.add_definition(
        name="distinct-roles",
        meaning="Distinguish responsibilities.",
        body=AcceptanceCheckDefinition(
            statement=MeaningText(
                value="The provider and deployer have different definition identities."
            ),
            requirement=CheckRequirement.REQUIRED,
            predicate=DistinctDefinitionsCheck(left=provider, right=deployer),
        ),
    )
    _ = builder.add_definition(
        name="human-check",
        meaning="Inspect the allocation of duties.",
        body=AcceptanceCheckDefinition(
            statement=MeaningText(value="A reviewer confirms interpretation of the source."),
            requirement=CheckRequirement.ADVISORY,
            predicate=ManualCriterion(),
        ),
    )
    plan = builder.build_change_plan(reason="Review the initial concepts and checks.")
    case = await model.propose_change_plan(plan=plan)
    _ = await model.record_decision(case=case, decision=AcceptChanges(reason=plan.reason))
    first = await model.compile()
    again = await model.compile()
    assert first.id != again.id
    assert first.content_hash == again.content_hash
    _ = await model.propose_definition(
        name="pending",
        meaning="An unreviewed term.",
        body=ConceptDefinition(),
        reason="Inspect the term separately.",
    )
    changed = await model.compile()
    assert changed.content_hash == first.content_hash
    assert changed.review_snapshot_hash == first.review_snapshot_hash
    assert changed.decision_summaries == first.decision_summaries
    assert changed.content == first.content
    reopened_project = await Client(actor="editor", config=config).get_project(name=project.name)
    reopened = await reopened_project.get_model(name=model.info.name)
    stored = await reopened.get_candidate(candidate_id=first.id)
    assert stored == first
    report = await reopened.validate(candidate=stored)
    assert report.candidate_hash == first.content_hash
    assert not report.issues
    assert tuple(result.outcome for result in report.acceptance) == (
        CheckOutcome.PASS,
        CheckOutcome.UNKNOWN,
    )
    with pytest.raises(StaleStateError):
        _ = await reopened.validate(candidate=replace(stored, description="Modified."))
    events = (await reopened.get_audit_history()).items
    assert events[-1].action is AuditAction.VALIDATE
