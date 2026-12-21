"""Check partial scope and private decision history through separate SDK clients."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk
from tests.support.discovery.charge_review import (
    PRIVATE,
    TAX,
    ChargeGateway,
    charge_review,
    mixed_history,
)
from tests.support.discovery.create_discovery_workspace import create_discovery_workspace
from tests.support.discovery.v23_gateway import V23Gateway

if TYPE_CHECKING:
    from pathlib import Path

    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

_ACCEPT = dk.AcceptChanges(reason="Verified against the charge schedule.")


def _assess(
    impact: dk.ReviewImpact,
    material: dk.ScopeDisposition = dk.ScopeDisposition.QUALIFIED,
    *,
    excluded: dk.ReviewCase | None = None,
) -> tuple[dk.ImpactAssessment, ...]:
    return tuple(
        dk.ImpactAssessment(
            gap=gap,
            disposition=material if gap.material else dk.ScopeDisposition.EXCLUDED,
            excluded_proposal=None
            if excluded is None or (gap.material and material is not dk.ScopeDisposition.EXCLUDED)
            else excluded.proposal_ids[0],
            reason=TAX
            if gap.material
            else "The retained charges are independent of this omitted proposal.",
        )
        for run in impact.runs
        for gap in run.gaps
    )


async def test_exclusion_requires_a_distinct_proposal_before_commit(tmp_path: Path) -> None:
    workspace = await charge_review(tmp_path)
    model = workspace.model
    case = workspace.cases["estimate"]
    preview = await model.preview_decision(
        case=case, decision=_qualified_estimate(case, workspace.run.id)
    )

    for excluded in (None, case):
        with pytest.raises(dk.InvalidDecisionError, match="distinct proposal"):
            _ = await model.record_decision(
                preview=preview, assessments=_assess(preview, excluded=excluded)
            )

    assert (await model.get_review_history(case_id=case.id)).items == ()
    assert await model.get_review_case(case_id=case.id) == case
    assert not (await model.list_definitions()).items


async def test_partial_estimate_requires_supported_condition_and_closed_scope(
    tmp_path: Path,
) -> None:
    workspace = await charge_review(tmp_path)
    model, cases = workspace.model, workspace.cases
    case = cases["estimate"]
    raw = await model.preview_decision(case=case, decision=_ACCEPT)
    await _check_unqualified(model, raw, run=workspace.run, excluded=cases["compares"])
    deferred = await mixed_history(workspace)
    assert deferred.question is not None
    await _check_deferral(model, deferred, excluded=cases["compares"])
    edit = _qualified_estimate(case, workspace.run.id)
    support = edit.support
    assert support is not None
    preview = await model.preview_decision(case=case, decision=edit)
    assert preview.closure is not None
    assert preview.closure.support == (support,)
    assert preview.closure.case_ids == (case.id,)
    assert preview.closure.run_ids == (workspace.run.id,)
    assert not preview.closure.question_ids
    with pytest.raises(dk.InvalidDecisionError):
        _ = await model.record_decision(
            preview=preview, assessments=_assess(raw, excluded=cases["compares"])
        )
    assessments = _assess(preview, excluded=cases["compares"])
    result = await model.record_decision(case=case, decision=edit, assessments=assessments)
    other = dk.Client(actor="reviewer", config=dk.ClientConfiguration(base_dir=tmp_path))
    reopened = await (await other.get_project(name="delivery")).get_model(name="charges")
    estimate = await reopened.get_definition(name="estimate")
    assert estimate.support is not None
    assert estimate.support.qualifications == support.qualifications
    resolved = await reopened.get_review_case(case_id=case.id)
    assert resolved.review is not None
    assert resolved.review.decision_id == result.decision_id
    assert resolved.review.revisions == ((estimate.id, estimate.revision),)
    assert resolved.review.case_ids == (case.id,)
    assert resolved.review.assessments == assessments
    assert resolved.review.runs == preview.runs
    assert resolved.schema_review == case.schema_review
    comparison = await reopened.get_review_case(case_id=cases["compares"].id)
    blocked = await reopened.preview_decision(case=comparison, decision=_ACCEPT)
    assert blocked.closure is not None
    assert blocked.closure.scope_decision_ids == (result.decision_id,)
    assert blocked.closure.decision_ids == (result.decision_id,)
    assert blocked.closure.missing_definition_ids == (deferred.definitions[0].id,)
    assert blocked.closure.question_ids == (deferred.question.id,)
    assert set(blocked.closure.case_ids) == {comparison.id, deferred.id, case.id}
    assert all(marker not in repr(blocked.closure) for marker in PRIVATE)
    with pytest.raises(dk.InvalidDecisionError):
        _ = await reopened.record_decision(
            preview=blocked, assessments=_assess(blocked, excluded=cases["insurance"])
        )
    assert (await reopened.get_review_case(case_id=comparison.id)).status is dk.CaseStatus.PENDING
    for name, marker in zip(
        ("final-charge", "insurance", "surcharge", "freight"), PRIVATE, strict=True
    ):
        (record,) = (await reopened.get_review_history(case_id=cases[name].id)).items
        assert record.action.reason == marker
    await _published_subset(reopened, estimate, assessments)
    assert (await other.inspect_database()).status == "ready"


async def _published_subset(
    reopened: dk.Model, estimate: dk.Definition, assessments: tuple[dk.ImpactAssessment, ...]
) -> None:
    prepared = await reopened.prepare_publication()
    release = await reopened.publish(
        publication=prepared,
        version="1",
        reason="Publish the reviewed estimate.",
    )
    payload = release.serialize()
    assert all(marker.encode() not in payload for marker in PRIVATE)
    archive = dk.DomainModelBundle.deserialize(payload=payload)
    assert archive.get_concept(name="estimate").support == estimate.support
    assert {d.name for d in archive.content.definitions} == {"estimate", "shipping"}
    (contribution,) = archive.publication.candidate.discovery_scopes
    assert contribution.attempts[0].status == dk.RunStatus.PARTIALLY_FAILED
    assert {g.reason for g in contribution.gaps} == {a.reason for a in assessments}


async def _check_deferral(
    model: dk.Model, deferred: dk.ReviewCase, *, excluded: dk.ReviewCase
) -> None:
    assert deferred.review is not None
    assert deferred.question is not None
    deferred_impact = await model.preview_decision(case=deferred, decision=_ACCEPT)
    assert any(
        gap.question_id == deferred.question.id and gap.material
        for run in deferred_impact.runs
        for gap in run.gaps
    )
    with pytest.raises(dk.InvalidDecisionError):
        _ = await model.record_decision(
            preview=deferred_impact,
            assessments=_assess(deferred_impact, dk.ScopeDisposition.EXCLUDED, excluded=excluded),
        )


def _qualified_estimate(case: dk.ReviewCase, run_id: dk.DiscoveryRunId) -> dk.EditDefinition:
    target = case.definitions[0]
    citation = case.evidence[0]
    witness = dk.EvidenceWitness.cite(
        evidence=citation, meaning=target.meaning, role=dk.WitnessRole.DIRECT
    )
    support = dk.ProposedSupport(
        origin=dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED, run_id=run_id),
        evidence=(dk.WitnessGroup(witnesses=(witness,)),),
        qualifications=(dk.Qualification(kind=dk.QualificationKind.CONDITION, clause=TAX),),
    )
    return dk.EditDefinition(
        target=target, support=support, reason="Retain the explicit tax limitation."
    )


async def test_corrected_evidence_then_new_revision_keeps_both_judgments(tmp_path: Path) -> None:
    workspace = await charge_review(tmp_path)
    model = workspace.model
    case = workspace.cases["estimate"]
    config = dk.ClientConfiguration(base_dir=tmp_path)
    project = await dk.Client(actor="reviewer", config=config).get_project(name="delivery")
    peer = await project.get_model(name="charges")
    fresh = await project.ingest_source(
        name="amendment",
        source=dk.Statement(
            text="The estimated delivery charge now includes applicable taxes.",
            speaker=dk.Person(id=dk.PersonId(value="owner"), name="Lee", role="Owner"),
            context="Revised schedule",
            form=dk.StatementForm.QUOTATION,
            intent=dk.StatementIntent.ASSERTION,
        ),
    )
    target = case.definitions[0]
    witness = dk.EvidenceWitness.cite(
        evidence=fresh.evidence[0], meaning=target.meaning, role=dk.WitnessRole.DIRECT
    )
    support = dk.ProposedSupport(
        origin=dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED),
        evidence=(dk.WitnessGroup(witnesses=(witness,)),),
    )
    correction = dk.EditDefinition(
        target=target,
        evidence=tuple(fresh.evidence),
        support=support,
        reason="Use the amended charge schedule.",
    )
    preview = await model.preview_decision(case=case, decision=correction)
    assessments = _assess(
        preview, dk.ScopeDisposition.CORRECTED, excluded=workspace.cases["compares"]
    )
    recorded = await model.record_decision(preview=preview, assessments=assessments)
    approved = await peer.get_definition(name="estimate")
    assert approved.evidence == fresh.evidence
    assert approved.support is not None
    assert approved.support.evidence == support.evidence
    before = await peer.get_review_case(case_id=case.id)
    assert before.evidence == case.evidence
    assert before.review is not None
    assert before.review.assessments == assessments
    draft = await peer.draft_changes()
    changed = replace(
        support,
        qualifications=(
            dk.Qualification(
                kind=dk.QualificationKind.CONDITION, clause="Includes applicable taxes."
            ),
        ),
    )
    draft.revise_support(definition=approved, support=changed, evidence=fresh.evidence)
    proposal = await peer.submit_changes(draft=draft, reason="Make the tax policy explicit.")
    receipt = await peer.record_decision(case=proposal, decision=_ACCEPT)
    with pytest.raises(dk.StaleStateError):
        _ = await model.record_decision(preview=preview, assessments=assessments)
    current = await model.get_definition(name="estimate")
    assert current.revision == approved.revision + 1
    assert current.support is not None
    assert current.support.qualifications == changed.qualifications
    (decision,) = current.support.decisions
    assert decision.id in receipt.member_decision_ids
    assert decision.supersedes == recorded.decision_id
    assert approved in (await model.get_definition_history(definition_id=current.id)).items
    assert await model.get_review_case(case_id=case.id, version=before.version) == before
    assert (await dk.Client(actor="reviewer", config=config).inspect_database()).status == "ready"


async def _check_unqualified(
    model: dk.Model, raw: dk.ReviewImpact, *, run: dk.DiscoveryResult, excluded: dk.ReviewCase
) -> None:
    (scope,) = raw.runs
    assert scope.outcome.failures == run.failures
    assert any(gap.material and TAX in gap.detail for gap in scope.gaps)
    for choice in dk.ScopeDisposition:
        with pytest.raises(dk.InvalidDecisionError):
            _ = await model.record_decision(
                preview=raw, assessments=_assess(raw, choice, excluded=excluded)
            )


async def test_connected_scope_refuses_missing_endpoint_then_commits_the_closed_group(
    tmp_path: Path,
) -> None:
    workspace = await charge_review(tmp_path)
    cases = workspace.cases
    model = workspace.model
    edit = _qualified_estimate(cases["estimate"], workspace.run.id)
    altered = await model.draft_changes()
    altered.include_case(
        case=replace(cases["estimate"], reason="Different proposal."), decision=edit
    )
    with pytest.raises(dk.StaleStateError):
        _ = await model.submit_changes(draft=altered, reason="Review altered case.")
    broken = await model.draft_changes()
    broken.include_case(case=cases["estimate"], decision=edit)
    broken.include_case(case=cases["final-charge"], decision=dk.RejectChanges(reason="Missing."))
    broken.include_case(case=cases["compares"], decision=_ACCEPT)
    with pytest.raises(dk.InvalidDecisionError, match="shape references"):
        _ = await model.submit_changes(draft=broken, reason="Cannot compare.")
    assert not (await model.list_definitions()).items
    for name in ("estimate", "final-charge", "compares"):
        assert await model.get_review_case(case_id=cases[name].id) == cases[name]

    async def submit(draft: dk.ModelDraft) -> dk.ReviewCase:
        return await model.submit_changes(
            draft=draft, reason="Review comparison.", idempotency_key="connected"
        )

    connected = await model.draft_changes()
    connected.include_case(case=cases["estimate"], decision=edit)
    connected.include_case(case=cases["final-charge"], decision=_ACCEPT)
    connected.include_case(case=cases["compares"], decision=_ACCEPT)
    parent = await submit(connected)
    assert parent == await submit(connected)
    proposed = await model.preview_decision(case=parent, decision=_ACCEPT)
    (scope,) = proposed.runs
    assert {item[0] for item in scope.retained} == {
        cases[name].definitions[0].id for name in ("estimate", "final-charge", "compares")
    }
    with pytest.raises(dk.InvalidDecisionError):
        _ = await model.record_decision(preview=proposed)
    assert not (await model.list_definitions()).items
    choices = _assess(proposed, excluded=cases["insurance"])
    receipt = await model.record_decision(preview=proposed, assessments=choices)
    client = dk.Client(actor="reviewer", config=dk.ClientConfiguration(base_dir=tmp_path))
    other = await (await client.get_project(name="delivery")).get_model(name="charges")
    assert parent == await submit(connected)
    result = await other.get_review_case(case_id=parent.id)
    assert result.review is not None
    assert result.review.decision_id == receipt.decision_id
    assert result.review.assessments == choices
    assert {item.name for item in (await other.list_definitions()).items} == {
        "estimate",
        "final-charge",
        "compares",
    }
    assert (await client.inspect_database()).status == "ready"


async def test_other_runs_cannot_change_a_recorded_subset(tmp_path: Path) -> None:
    workspace = await charge_review(tmp_path)
    case = workspace.cases["estimate"]
    sources = (case.evidence[0].source,)
    preview = await workspace.model.preview_decision(
        case=case, decision=_qualified_estimate(case, workspace.run.id)
    )
    unavailable = dk.Client(
        actor="owner",
        config=dk.ClientConfiguration(base_dir=tmp_path, model_gateway=V23Gateway(malformed=True)),
    )
    other = await (await unavailable.get_project(name="delivery")).get_model(name="charges")
    failed = await other.discover(sources=sources, idempotency_key="failed")
    assert failed.status is dk.RunStatus.FAILED
    receipt = await workspace.model.record_decision(
        preview=preview, assessments=_assess(preview, excluded=workspace.cases["compares"])
    )
    prior = await other.get_review_case(case_id=receipt.case_id)
    assert prior.review is not None
    assert prior.review.runs == preview.runs
    complete = dk.Client(
        actor="owner",
        config=dk.ClientConfiguration(
            base_dir=tmp_path, model_gateway=ChargeGateway(complete=True)
        ),
    )
    model = await (await complete.get_project(name="delivery")).get_model(name="charges")
    next_run = await model.discover(sources=sources, idempotency_key="completed")
    assert next_run.status is dk.RunStatus.NEEDS_REVIEW
    assert next_run.id != workspace.run.id
    cases = await model.list_review_cases(run_id=next_run.id, kind=dk.CaseKind.SOURCE_ALIGNMENT)
    final = next(item for item in cases.items if item.definitions[0].name == "final-charge")
    proposed = await model.preview_decision(case=final, decision=_ACCEPT)
    assert not proposed.blockers
    _ = await model.record_decision(preview=proposed)
    assert await model.get_review_case(case_id=prior.id, version=prior.version) == prior
    assert (
        await model.get_discovery_run(run_id=workspace.run.id)
    ).status is dk.RunStatus.PARTIALLY_FAILED
    assert (await complete.inspect_database()).status == "ready"


async def test_connected_scope_requires_only_the_retained_runs_assessments(tmp_path: Path) -> None:
    workspace = await charge_review(tmp_path)
    model = workspace.model
    retained = workspace.cases["final-charge"]
    other = await model.discover(sources=(retained.evidence[0].source,), idempotency_key="other")
    cases = await model.list_review_cases(run_id=other.id, kind=dk.CaseKind.SOURCE_ALIGNMENT)
    rejected = next(item for item in cases.items if item.definitions[0].name == "estimate")
    draft = await model.draft_changes()
    draft.include_case(case=retained, decision=_ACCEPT)
    draft.include_case(case=rejected, decision=dk.RejectChanges(reason="Drop the estimate."))
    parent = await model.submit_changes(draft=draft, reason="Keep the final fee.")
    preview = await model.preview_decision(case=parent, decision=_ACCEPT)
    scopes = {item.outcome.run_id: item for item in preview.runs}
    assert not scopes[other.id].retained
    assert any(gap.material and not gap.supported for gap in scopes[other.id].gaps)
    assert {issue.path[1] for issue in preview.blockers} == {workspace.run.id.value}
    choices = tuple(
        dk.ImpactAssessment(
            gap=gap,
            disposition=dk.ScopeDisposition.EXCLUDED,
            excluded_proposal=workspace.cases["compares"].proposal_ids[0],
            reason="The final fee does not depend on comparing the estimate.",
        )
        for gap in scopes[workspace.run.id].gaps
    )
    with pytest.raises(dk.InvalidDecisionError):
        _ = await model.record_decision(preview=preview)
    with pytest.raises(dk.InvalidDecisionError):
        _ = await model.record_decision(preview=preview, assessments=_assess(preview))
    _ = await model.record_decision(preview=preview, assessments=choices)
    result = await model.get_review_case(case_id=parent.id)
    assert result.review is not None
    assert result.review.assessments == choices
    assert result.review.runs == preview.runs
    assert {item.name for item in (await model.list_definitions()).items} == {"final-charge"}


@pytest.mark.parametrize("mapped", [True, False])
async def test_resumed_occurrence_keeps_its_decision_and_original_correction_scope(
    tmp_path: Path, database_backend: DatabaseBackend, *, mapped: bool
) -> None:
    workspace = await charge_review(tmp_path, config=database_backend.config)
    model = workspace.model
    freight = workspace.cases["freight"]
    draft = await model.draft_changes()
    _ = draft.add_concept(name="shipping", meaning="Cost of shipping.")
    _ = draft.add_concept(name="transport", meaning="Transport charges.")
    local = await model.submit_changes(draft=draft, reason="Define the local terms.")
    _ = await model.record_decision(case=local, decision=_ACCEPT)
    original = await model.preview_decision(
        case=freight,
        decision=freight.same_as(
            definition=await model.get_definition(name="shipping"), reason="Shipping charge."
        )
        if mapped
        else dk.Exclude(scope_text="Freight", reason="Charged separately."),
    )
    receipt = await model.record_decision(
        preview=original,
        assessments=_assess(original, excluded=workspace.cases["compares"]) if mapped else (),
    )
    client = dk.Client(
        actor="reviewer",
        config=database_backend.config.model_copy(
            update={"model_gateway": ChargeGateway(complete=True)}
        ),
    )
    other = await (await client.get_project(name="delivery")).get_model(name="charges")
    resumed = await other.resume_discovery(run_id=workspace.run.id)
    assert resumed.reconciliation_id is not None
    assert resumed.reconciliation_id != freight.reconciliation_id
    pending = await other.list_review_cases(run_id=resumed.id, status=dk.CaseStatus.PENDING)
    assert not any(
        set(case.proposal_ids).intersection(freight.proposal_ids) for case in pending.items
    )
    alignment = await other.get_alignment(alignment_id=resumed.reconciliation_id)
    reused = [
        item.reused_decision_id
        for item in alignment.suggestions
        if item.proposal_ids == freight.proposal_ids
    ]
    assert reused == ([receipt.decision_id] if mapped else [])

    correction = await other.reopen_review_case(
        case=await other.get_review_case(case_id=freight.id),
        reason="Use transport costs.",
    )
    change = correction.same_as(
        definition=await other.get_definition(name="transport"),
        reason="Transport includes freight.",
    )
    preview = await other.preview_decision(case=correction, decision=change)
    (scope,) = preview.runs
    assert scope.outcome.version == workspace.run.version
    assert scope.outcome.failures == workspace.run.failures
    assert scope.outcome.reconciliation_id == freight.reconciliation_id
    assert scope.gaps
    with pytest.raises(dk.InvalidDecisionError):
        _ = await other.record_decision(preview=preview)
    _ = await other.record_decision(
        preview=preview, assessments=_assess(preview, excluded=workspace.cases["compares"])
    )
    (replacement,) = (await model.get_review_history(case_id=correction.id)).items
    assert replacement.supersedes_decision_id == receipt.decision_id
    resolved = await model.get_review_case(case_id=correction.id)
    assert resolved.review is not None
    assert resolved.review.runs == preview.runs


async def test_correction_reopens_confirmation_with_a_new_inspection(
    tmp_path: Path, database_backend: DatabaseBackend
) -> None:
    model, source = await create_discovery_workspace(
        path=tmp_path, gateway=V23Gateway(), config=database_backend.config
    )
    run = await model.discover(sources=(source,))
    (subject,) = (
        await model.list_review_cases(run_id=run.id, kind=dk.CaseKind.SOURCE_ALIGNMENT)
    ).items
    project = await dk.Client(actor="owner", config=database_backend.config).get_project(
        name="recruitment"
    )
    proof = await project.ingest_source(
        name="lookup-proof",
        source=dk.Statement(
            text="Our application code locates a provision.",
            speaker=dk.Person(id=dk.PersonId(value="owner"), name="Lee", role="Owner"),
            stated_at=datetime(2025, 1, 1, tzinfo=UTC),
            context="Lookup codes",
            form=dk.StatementForm.QUOTATION,
            intent=dk.StatementIntent.ASSERTION,
        ),
    )
    confirmation = await model.propose_confirmation(subject=subject, reason="Confirm the code.")
    decision = dk.ConfirmStatement.from_statement(
        source=proof, authority="Owner", reason="Verified."
    )
    receipt = await model.record_decision(case=confirmation, decision=decision)
    _ = await model.record_decision(
        case=subject, decision=dk.AcceptChanges(reason="Verified the code.")
    )
    correction = await model.reopen_review_case(
        case=await model.get_review_case(case_id=subject.id),
        reason="Review the code again.",
    )
    _ = await model.record_decision(
        case=correction,
        decision=dk.Exclude(scope_text="Lookup codes", reason="Outside this model."),
    )
    old = await model.get_review_case(case_id=confirmation.id, version=receipt.case_version)
    assert old.review is not None
    assert old.review.decision_id == receipt.decision_id
    pending = await model.list_review_cases(
        kind=dk.CaseKind.CONFIRMATION, status=dk.CaseStatus.PENDING
    )
    (fresh,) = pending.items
    assert fresh.confirmation_subject_id == correction.id
    assert fresh.review is None
    assert fresh.inspection is not None
    assert fresh.inspection != confirmation.inspection
    assert await model.get_review_case(case_id=fresh.id, version=1) == fresh
