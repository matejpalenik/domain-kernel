"""Exercise coordinated reservations and decisions using independent workspace clients."""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import closing
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from domain_kernel import (
    AcceptChanges,
    CaseKind,
    CaseStatus,
    Client,
    ClientConfiguration,
    ConceptDefinition,
    DatabaseCompatibilityError,
    DefinitionAlreadyExistsError,
    IdempotencyConflictError,
    InvalidDecisionError,
    ModelKind,
    RejectChanges,
    RelationshipCardinality,
    StaleStateError,
)
from domain_kernel._database import SQLiteSettings, SQLiteUnitOfWorkFactory
from domain_kernel.authoring import DomainModelBuilder
from domain_kernel.review.domain.models import CaseDecision
from domain_kernel.review.infrastructure.sqlite_review import SQLiteReviews
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from pathlib import Path

    from domain_kernel import DecisionRecord, ReviewReceipt
    from domain_kernel.modeling.api.model import Model
    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def test_connected_plan_is_reserved_once_and_reviewed_atomically(
    database_backend: DatabaseBackend,
) -> None:
    config = database_backend.config
    project = await Client(config=config).create_project(actor="author", name="recruitment")
    model = await project.create_model(
        actor="author",
        name="observed",
        kind=ModelKind.OBSERVED,
        description="Existing model.",
    )
    builder = DomainModelBuilder(model_info=model.info)
    applicant = builder.add_concept(display_name="Applicant", meaning="A person applying.")
    reviewer = builder.add_concept(
        display_name="Reviewer", meaning="An actor reviewing applications."
    )
    relation = builder.add_relationship(
        display_name="Reviews",
        meaning="The reviewer examines the applicant's application.",
        source=reviewer,
        target=applicant,
        cardinality=RelationshipCardinality.many_to_many(),
    )
    plan = builder.build_change_plan(reason="Represent the interaction in one change.")
    assert (await model.list_review_cases()).items == ()
    other_project = await Client(config=config).get_project(name=project.name)
    other_model = await other_project.get_model(name=model.info.name)
    original, duplicate = await asyncio.gather(
        model.propose_change_plan(actor="author", plan=plan),
        other_model.propose_change_plan(actor="author", plan=plan),
    )
    assert original == duplicate
    assert original.kind is CaseKind.CHANGE_SET
    assert len(original.generated_member_case_ids) == len(plan.operations)
    assert (await model.list_definitions()).items == ()

    with pytest.raises(IdempotencyConflictError):
        _ = await model.propose_change_plan(
            actor="another", plan=plan, idempotency_key="second-key"
        )
    first_member = await model.get_review_case(case_id=original.generated_member_case_ids[0])
    approval = AcceptChanges(reason="The combined graph preserves both endpoints.")
    with pytest.raises(InvalidDecisionError, match="parent"):
        _ = await model.record_decision(actor="reviewer", case=first_member, decision=approval)
    impact = await model.preview_decision(case=original, decision=approval)
    assert len(impact.definition_changes) == len(plan.operations)
    assert not impact.blockers
    receipt = await model.record_decision(actor="reviewer", case=original, decision=approval)
    assert len(receipt.member_decision_ids) == len(plan.operations)
    loaded = await other_model.get_relationship(relationship_id=relation)
    assert loaded.body.source_concept_id == reviewer
    assert loaded.body.target_concept_id == applicant


@pytest.mark.parametrize("damage", ["missing", "reordered"])
async def test_receipt_preserves_decision_member_order(tmp_path: Path, damage: str) -> None:
    client = Client(config=ClientConfiguration(base_dir=tmp_path))
    project = await client.create_project(actor="author", name="recruitment")
    model = await project.create_model(
        actor="author", name="roles", kind=ModelKind.OBSERVED, description="Recruitment roles."
    )
    builder = DomainModelBuilder(model_info=model.info)
    _ = builder.add_concept(display_name="Applicant", meaning="A person applying.")
    _ = builder.add_concept(display_name="Reviewer", meaning="A person reviewing applications.")
    plan = builder.build_change_plan(reason="Review both roles together.")
    case = await model.propose_change_plan(actor="author", plan=plan)
    approval = AcceptChanges(reason="Both roles agreed.")
    receipt = await model.record_decision(
        actor="reviewer", case=case, decision=approval, idempotency_key="roles"
    )
    first, second = receipt.member_decision_ids
    assert (
        await model.record_decision(
            actor="reviewer", case=case, decision=approval, idempotency_key="roles"
        )
        == receipt
    )

    changed = replace(receipt, member_decision_ids=() if damage == "missing" else (second, first))
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert (
            conn.execute(
                "UPDATE dk_decision SET receipt=? WHERE id=?",
                (RecordCodec.encode(value=changed), receipt.decision_id.value),
            ).rowcount
            == 1
        )

    before = await asyncio.to_thread(path.read_bytes)
    report = await client.inspect_database()
    assert report.record_family == "review_receipt"
    assert report.record_id == receipt.decision_id.value
    transactions = SQLiteUnitOfWorkFactory(settings=SQLiteSettings(path=path))
    with pytest.raises(DatabaseCompatibilityError) as invalid:
        async with transactions() as transaction, transaction.begin(read_only=True):
            _ = await transaction.reviews.receipt(
                scope=model.scope, decision_id=receipt.decision_id
            )
    assert invalid.value.inspection == report
    with pytest.raises(DatabaseCompatibilityError) as replay:
        _ = await model.record_decision(
            actor="reviewer", case=case, decision=approval, idempotency_key="roles"
        )
    assert replay.value.inspection == report
    assert before == await asyncio.to_thread(path.read_bytes)


async def test_mixed_rejection_releases_existing_case_and_preserves_exact_history(
    database_backend: DatabaseBackend,
) -> None:
    project = await Client(config=database_backend.config).create_project(
        actor="author",
        name="recruitment",
    )
    model = await project.create_model(
        actor="author",
        name="observed",
        kind=ModelKind.OBSERVED,
        description="Existing model.",
    )
    pending = await model.propose_definition(
        actor="author",
        name="reviewer",
        meaning="An actor reviewing candidates.",
        body=ConceptDefinition(),
        reason="Consider the reviewer role.",
    )
    builder = DomainModelBuilder(model_info=model.info)
    _ = builder.add_concept(display_name="Applicant", meaning="A person applying.")
    approval = AcceptChanges(reason="The role is in scope.")
    builder.include_case(case=pending, decision=approval)
    plan = builder.build_change_plan(reason="Review the actors jointly.")
    submitted = await model.propose_change_plan(actor="author", plan=plan)
    with pytest.raises(StaleStateError):
        _ = await model.propose_change_set(
            actor="author",
            decisions=[
                CaseDecision(
                    case_id=pending.id, expected_version=pending.version, decision=approval
                )
            ],
            expected_workspace_revision=model.info.revision,
            reason="Group old version.",
        )
    _ = await model.record_decision(
        actor="reviewer",
        case=submitted,
        decision=RejectChanges(reason="Review the actors separately."),
    )
    replay = await model.propose_change_plan(actor="author", plan=plan)
    assert replay.status is CaseStatus.RESOLVED
    assert replay.id == submitted.id
    assert (await model.get_review_history(case_id=pending.id)).items == ()
    released = await model.get_review_case(case_id=pending.id)
    assert released.status is CaseStatus.PENDING
    assert released.grouped_by_case_id is None
    parent_history = (await model.get_review_history(case_id=submitted.id)).items[0]
    assert parent_history.released_case_ids == (pending.id,)
    assert parent_history.change_plan == plan
    new_case = await model.propose_definition(
        actor="author",
        name="applicant",
        meaning="A person applying to a specific role.",
        body=ConceptDefinition(),
        reason="Create a fresh proposal.",
    )
    rejected_case = await model.get_review_case(case_id=submitted.generated_member_case_ids[0])
    assert rejected_case.status is CaseStatus.RESOLVED
    assert rejected_case.definitions[0].id != new_case.definitions[0].id


async def test_partial_reservation_failure_has_no_orphan_members(
    database_backend: DatabaseBackend,
) -> None:
    project = await Client(config=database_backend.config).create_project(
        actor="author",
        name="recruitment",
    )
    model = await project.create_model(
        actor="author",
        name="observed",
        kind=ModelKind.OBSERVED,
        description="Existing model.",
    )
    pending = await model.propose_definition(
        actor="author",
        name="reserved",
        meaning="Meaning under separate inspection.",
        body=ConceptDefinition(),
        reason="Reserve the existing name.",
    )
    builder = DomainModelBuilder(model_info=model.info)
    _ = builder.add_concept(name="first", meaning="This reservation must roll back.")
    _ = builder.add_concept(name="reserved", meaning="This name already has a pending owner.")
    plan = builder.build_change_plan(reason="Try the proposed joined vocabulary.")

    with pytest.raises(DefinitionAlreadyExistsError):
        _ = await model.propose_change_plan(actor="author", plan=plan)
    assert (await model.list_review_cases()).items == (pending,)
    assert (await model.list_definitions()).items == ()
    _ = await model.propose_definition(
        actor="author",
        name="first",
        meaning="A fresh independent definition.",
        body=ConceptDefinition(),
        reason="Verify the name is free.",
    )


async def test_competing_decisions_commit_once_across_clients(
    database_backend: DatabaseBackend,
) -> None:
    config = database_backend.config
    project = await Client(config=config).create_project(actor="author", name="recruitment")
    model = await project.create_model(
        actor="author", name="review", kind=ModelKind.PROPOSED, description="Review the plan."
    )
    builder = DomainModelBuilder(model_info=model.info)
    _ = builder.add_concept(name="reviewer", meaning="A person screening applications.")
    case = await model.propose_change_plan(
        actor="author", plan=builder.build_change_plan(reason="Define the reviewer role.")
    )
    reopened = await Client(config=config).get_project(name=project.name)
    competitor = await reopened.get_model(name=model.info.name)

    barrier = asyncio.Barrier(2)

    async def decide(
        *, selected: Model, actor: str, outcome: AcceptChanges | RejectChanges
    ) -> bool:
        inspected = await selected.get_review_case(case_id=case.id)
        preview = await selected.preview_decision(case=inspected, decision=outcome)
        _ = await barrier.wait()
        try:
            receipt = await selected.record_decision(
                actor=actor, preview=preview, idempotency_key=actor
            )
        except StaleStateError:
            return False
        assert (
            await selected.record_decision(
                actor=actor, case=inspected, decision=outcome, idempotency_key=actor
            )
            == receipt
        )
        return True

    results = await asyncio.gather(
        decide(
            selected=model,
            actor="reviewer-a",
            outcome=AcceptChanges(reason="The role is in scope."),
        ),
        decide(
            selected=competitor,
            actor="reviewer-b",
            outcome=RejectChanges(reason="The role is unclear."),
        ),
    )
    assert sorted(results) == [False, True]
    history = await competitor.get_review_history(case_id=case.id)
    assert len(history.items) == 1
    assert history.items[0].actor == ("reviewer-a" if results[0] else "reviewer-b")
    assert len((await competitor.list_definitions()).items) == int(results[0])


async def test_connected_draft_edits_latest_then_seals_and_recovers(
    database_backend: DatabaseBackend,
) -> None:
    project = await Client(config=database_backend.config).create_project(
        actor="author", name="orders"
    )
    model = await project.create_model(
        actor="author", name="charges", kind=ModelKind.OBSERVED, description="Reviewed charges."
    )
    draft = await model.draft_changes()
    earlier = await model.draft_changes()
    _ = earlier.add_concept(name="stale", meaning="An earlier meaning.")
    estimate = draft.add_concept(name="estimate", meaning="Original.", aliases=("quoted",))
    final = draft.add_concept(name="final", meaning="Final charge.")
    compares = draft.add_relationship(
        display_name="Compared with",
        meaning="Compare two charges.",
        source=estimate,
        target=final,
        cardinality=RelationshipCardinality.many_to_many(),
    )
    first = draft.get_concept(concept_id=estimate)
    draft.edit_concept(concept=first, meaning="Quoted.", display_name="Estimated charge")
    draft.edit_concept(concept=draft.get_concept(name="estimate"), meaning="Quoted without taxes.")
    current = draft.get_concept(concept_id=estimate)
    assert current.aliases == first.aliases
    assert current.display_name == "Estimated charge"
    assert not (await model.list_review_cases()).items
    assert not (await model.list_definitions()).items
    pending = await model.submit_changes(
        draft=draft, actor="author", reason="Review comparison.", idempotency_key="submit"
    )
    assert pending.status is CaseStatus.PENDING
    assert not (await model.list_definitions()).items
    with pytest.raises(InvalidDecisionError, match="sealed"):
        _ = draft.add_concept(name="another", meaning="Should fail.")
    with pytest.raises(StaleStateError):
        _ = await model.submit_changes(draft=earlier, actor="author", reason="Stale base.")
    preview = await model.preview_decision(
        case=pending, decision=AcceptChanges(reason="Checked the comparison.")
    )
    assert not preview.blockers
    altered = replace(preview, decision=AcceptChanges(reason="Changed after inspection."))
    with pytest.raises(InvalidDecisionError):
        _ = await model.record_decision(preview=altered, actor="reviewer")
    _ = await model.record_decision(preview=preview, actor="reviewer")
    assert (await model.get_concept(concept_id=estimate)).meaning == "Quoted without taxes."
    assert (
        await model.get_relationship(relationship_id=compares)
    ).body.source_concept_id == estimate
    assert (
        await model.submit_changes(
            draft=draft, actor="author", reason="Review comparison.", idempotency_key="submit"
        )
        == pending
    )


async def test_loss_after_first_member_write_rolls_back_the_connected_change(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = ClientConfiguration(base_dir=tmp_path)
    project = await Client(config=config).create_project(actor="author", name="orders")
    model = await project.create_model(
        actor="author", name="charges", kind=ModelKind.PROPOSED, description="Review together."
    )
    draft = await model.draft_changes()
    estimate = draft.add_concept(name="estimate", meaning="An estimated charge.")
    final = draft.add_concept(name="final", meaning="The final charge.")
    _ = draft.add_relationship(
        display_name="Compared with",
        meaning="Compare two charges.",
        source=estimate,
        target=final,
        cardinality=RelationshipCardinality.many_to_many(),
    )
    case = await model.submit_changes(actor="author", draft=draft, reason="Review comparison.")
    action = AcceptChanges(reason="Verified the participants.")
    preview = await model.preview_decision(case=case, decision=action)
    original = SQLiteReviews.record
    written: list[DecisionRecord] = []

    async def interrupt(
        self: SQLiteReviews, *, decision: DecisionRecord, receipt: ReviewReceipt
    ) -> None:
        await original(self, decision=decision, receipt=receipt)
        written.append(decision)
        raise RuntimeError("Interrupted after member write")

    with monkeypatch.context() as patch:
        patch.setattr(SQLiteReviews, "record", interrupt)
        with pytest.raises(RuntimeError, match="Interrupted after member write"):
            _ = await model.record_decision(
                actor="reviewer", preview=preview, idempotency_key="review"
            )
    (rolled_back,) = written
    assert rolled_back.case_id in case.generated_member_case_ids
    reopened = await (await Client(config=config).get_project(name="orders")).get_model(
        name="charges"
    )
    assert not (await reopened.list_definitions()).items
    for identity in (case.id, *case.generated_member_case_ids):
        assert not (await reopened.get_review_history(case_id=identity)).items
    fresh = await reopened.get_review_case(case_id=case.id)
    assert fresh == case
    result = await reopened.record_decision(
        actor="reviewer", case=fresh, decision=action, idempotency_key="review"
    )
    assert result.member_decision_ids
    assert rolled_back.id not in result.member_decision_ids
    assert len((await model.list_definitions()).items) == len(case.generated_member_case_ids)
    assert (
        await model.record_decision(actor="reviewer", preview=preview, idempotency_key="review")
        == result
    )
