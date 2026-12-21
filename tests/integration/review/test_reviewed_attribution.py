"""Authority attaches only at actual review, including grouped review and confirmations."""

from __future__ import annotations

import asyncio
from collections import Counter
from dataclasses import replace
from typing import TYPE_CHECKING, override

import pytest

import domain_kernel as dk
from domain_kernel.review.infrastructure.sqlite_review import SQLiteReviews
from tests.support.modeling.attribution import AT, AUTHOR, MEANING

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence
    from pathlib import Path

    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]
_ACCEPT = dk.AcceptChanges(reason="Checked the supporting assertions.")


class _FreightGateway(dk.ModelGateway):
    @override
    async def generate(self, *, request: dk.ModelRequest) -> dk.ModelResponse:
        return dk.ModelResponse(
            output_json=(
                '{"concepts":[{"name":"charge","display_name":"Charge",'
                '"meaning":"A freight fee.","citations":[1],"confidence":null}],'
                '"relationships":[]}'
            ),
            model_id="test/freight",
        )


async def _workspace(config: dk.ClientConfiguration) -> tuple[dk.Project, dk.Model]:
    project = await dk.Client(actor="editor", config=config).create_project(name="estimates")
    model = await project.create_model(
        name="fees", kind=dk.ModelKind.PROPOSED, description="Costs."
    )
    return project, model


async def _statement(project: dk.Project, name: str) -> dk.IngestedSource:
    return await project.ingest_source(
        name=name,
        source=dk.Statement(
            text=f"{name} confirms the freight meaning.",
            speaker=dk.Person(id=dk.PersonId(value=name), name=name, role="Owner"),
            stated_at=AT,
            context="Freight.",
            form=dk.StatementForm.QUOTATION,
            intent=dk.StatementIntent.ASSERTION,
        ),
    )


async def _confirm(
    model: dk.Model, subject: dk.ReviewCase, proof: dk.IngestedSource
) -> dk.ReviewReceipt:
    case = await model.propose_confirmation(subject=subject, reason="Seek proof.")
    return await model.record_decision(
        case=case,
        decision=dk.ConfirmStatement.from_statement(
            source=proof, authority="Owner", reason="Independent."
        ),
    )


async def _propose_statement(
    model: dk.Model, name: str, statement: dk.IngestedSource
) -> dk.ReviewCase:
    return await model.propose_definition(
        name=name,
        meaning=MEANING,
        body=dk.ConceptDefinition(),
        evidence=statement.evidence,
        support=dk.ProposedSupport(origin=dk.ConfirmedOrigin(statement=statement.evidence[0].id)),
        reason="Inspect the statement.",
    )


async def _retire(model: dk.Model, definition: dk.Definition) -> dk.Definition:
    case = await model.propose_definition_retirement(
        definition_id=definition.id,
        expected_revision=definition.revision,
        reason="Withdraw.",
    )
    _ = await model.record_decision(case=case, decision=_ACCEPT)
    return await model.get_definition(definition_id=definition.id)


async def test_proposal_rejects_a_bare_origin_before_reserving_the_name(tmp_path: Path) -> None:
    project, model = await _workspace(dk.ClientConfiguration(base_dir=tmp_path))

    with pytest.raises(TypeError, match="Propose unreviewed support"):
        _ = await model.propose_definition(
            name="fee",
            meaning=MEANING,
            body=dk.ConceptDefinition(),
            support=AUTHOR,  # pyright: ignore[reportArgumentType] -- untyped SDK caller
            reason="Use the local convention.",
        )

    assert (await model.list_review_cases()).items == ()
    pending = await _propose_statement(model, "fee", await _statement(project, "speaker"))
    assert pending.status is dk.CaseStatus.PENDING


async def test_confirmation_requires_independent_evidence_and_current_approval(
    tmp_path: Path,
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    project, model = await _workspace(config)
    statement = await _statement(project, "speaker")
    proof = await _statement(project, "confirmer")
    origin = dk.ConfirmedOrigin(statement=statement.evidence[0].id)
    pending = await _propose_statement(model, "fee", statement)
    with pytest.raises(dk.InvalidDecisionError, match="current confirmation"):
        _ = await model.record_decision(case=pending, decision=_ACCEPT)
    assert (await model.get_review_history(case_id=pending.id)).items == ()
    confirmation = await model.propose_confirmation(subject=pending, reason="Seek proof.")
    with pytest.raises(dk.InvalidDecisionError, match="separately"):
        _ = await model.record_decision(
            case=confirmation,
            decision=dk.ConfirmStatement.from_statement(
                source=statement, authority="Owner", reason="Same."
            ),
        )
    _ = await model.record_decision(
        case=confirmation,
        decision=dk.RejectChanges(reason="Proof requested."),
    )
    confirmation = await model.get_review_case(case_id=confirmation.id)
    assert confirmation.status is dk.CaseStatus.DEFERRED
    reviewer = await (
        await dk.Client(actor="reviewer", config=config).get_project(name="estimates")
    ).get_model(name="fees")
    confirmed = await reviewer.record_decision(
        case=confirmation,
        decision=dk.ConfirmStatement.from_statement(
            source=proof, authority="Owner", reason="Independent."
        ),
    )
    assert (await model.get_review_case(case_id=pending.id)).status is dk.CaseStatus.PENDING
    approver = await (
        await dk.Client(actor="approver", config=config).get_project(name="estimates")
    ).get_model(name="fees")
    accepted = await approver.record_decision(case=pending, decision=_ACCEPT)
    fresh = await (
        await dk.Client(actor="reviewer", config=config).get_project(name="estimates")
    ).get_model(name="fees")
    inspected = await fresh.get_concept(name="fee")
    assert inspected.support is not None
    assert inspected.support.origin == origin
    assert inspected.basis is dk.EvidenceBasis.STATEMENT
    assert inspected.evidence == (*statement.evidence, *proof.evidence)
    assert inspected.decision_ids == (confirmed.decision_id, accepted.decision_id)
    assert tuple(item.actor for item in inspected.support.decisions) == ("reviewer", "approver")
    changed = await fresh.propose_definition_revision(
        definition_id=inspected.id,
        expected_revision=inspected.revision,
        display_name=inspected.display_name,
        meaning="Includes tax.",
        body=inspected.body,
        evidence=statement.evidence,
        support=dk.ProposedSupport(origin=origin),
        reason="Reconsider tax.",
    )
    with pytest.raises(dk.InvalidDecisionError, match="current confirmation"):
        _ = await fresh.record_decision(case=changed, decision=_ACCEPT)
    assert await fresh.get_concept(name="fee") == inspected


async def test_approval_rechecks_for_ambiguous_confirmations_after_preview(
    database_backend: DatabaseBackend,
) -> None:
    project, model = await _workspace(database_backend.config)
    pending = await _propose_statement(model, "fee", await _statement(project, "speaker"))
    _ = await _confirm(model, pending, await _statement(project, "first"))
    _ = await model.preview_decision(case=pending, decision=_ACCEPT)

    _ = await _confirm(model, pending, await _statement(project, "second"))

    with pytest.raises(dk.InvalidDecisionError, match="current confirmation"):
        _ = await model.record_decision(case=pending, decision=_ACCEPT)
    assert (await model.get_review_history(case_id=pending.id)).items == ()


@pytest.mark.parametrize("database_backend", ["postgresql"], indirect=True)
async def test_manual_approval_rolls_back_if_another_confirmation_commits_during_review(
    database_backend: DatabaseBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = database_backend.config
    project, model = await _workspace(config)
    pending = await _propose_statement(model, "fee", await _statement(project, "speaker"))
    first = await _confirm(model, pending, await _statement(project, "first"))
    second = await model.propose_confirmation(subject=pending, reason="Recheck.")
    decision = dk.ConfirmStatement.from_statement(
        source=await _statement(project, "second"), authority="Owner", reason="Independent."
    )
    other_project = await dk.Client(actor="editor", config=config).get_project(name="estimates")
    other = await other_project.get_model(name="fees")
    proof_read, second_committed = asyncio.Event(), asyncio.Event()
    history = SQLiteReviews.history

    async def pause_after_proof(
        self: SQLiteReviews,
        *,
        scope: dk.ModelScope,
        case_id: dk.ReviewCaseId,
        limit: int,
        cursor: dk.PageCursor | None,
    ) -> dk.Page[dk.DecisionRecord]:
        page = await history(self, scope=scope, case_id=case_id, limit=limit, cursor=cursor)
        if case_id == first.case_id:
            proof_read.set()
            _ = await second_committed.wait()
        return page

    async def approve() -> None:
        with pytest.raises(dk.StaleStateError):
            _ = await model.record_decision(
                case=pending, decision=_ACCEPT, idempotency_key="approve-fee"
            )

    # Both clients use the shared review repository. Pause only the approval's real read.
    monkeypatch.setattr(SQLiteReviews, "history", pause_after_proof)
    async with asyncio.timeout(10), asyncio.TaskGroup() as tasks:
        _ = tasks.create_task(approve())
        _ = await proof_read.wait()
        receipt = await other.record_decision(case=second, decision=decision)
        audit = await other.get_audit_history()
        second_committed.set()

    reopened = await dk.Client(actor="editor", config=config).get_project(name="estimates")
    fresh = await reopened.get_model(name="fees")
    assert fresh.info.revision == receipt.workspace_revision
    assert await fresh.get_audit_history() == audit
    assert (await fresh.get_review_case(case_id=second.id)).status is dk.CaseStatus.RESOLVED
    assert await fresh.get_review_case(case_id=pending.id) == pending
    assert (await fresh.get_review_history(case_id=pending.id)).items == ()
    with pytest.raises(dk.DefinitionNotFoundError):
        _ = await fresh.get_definition(name="fee")
    with pytest.raises(dk.InvalidDecisionError, match="current confirmation"):
        _ = await fresh.record_decision(
            case=pending, decision=_ACCEPT, idempotency_key="approve-fee"
        )


async def test_group_reads_each_resolved_confirmation_once_per_operation(
    database_backend: DatabaseBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    project, model = await _workspace(database_backend.config)
    statement = await _statement(project, "speaker")
    decisions: list[dk.CaseDecision] = []
    proofs: dict[str, dk.ReviewReceipt] = {}
    for name in ("fee", "tax"):
        pending = await _propose_statement(model, name, statement)
        proofs[name] = await _confirm(model, pending, await _statement(project, name))
        decisions.append(
            dk.CaseDecision(case_id=pending.id, expected_version=pending.version, decision=_ACCEPT)
        )

    list_cases = SQLiteReviews.list
    reads: Counter[dk.ReviewCaseId] = Counter()

    async def observe_pages(  # noqa: PLR0913 - Preserve the review repository's list filters.
        self: SQLiteReviews,
        *,
        scope: dk.ModelScope,
        kind: dk.CaseKind | None,
        status: dk.CaseStatus | None,
        limit: int,
        cursor: dk.PageCursor | None,
        run_id: dk.DiscoveryRunId | None = None,
        reconciliation_id: dk.AlignmentId | None = None,
    ) -> dk.Page[dk.ReviewCase]:
        # Force a page boundary between proofs without creating a hundred review cases.
        resolved = kind is dk.CaseKind.CONFIRMATION and status is dk.CaseStatus.RESOLVED
        page = await list_cases(
            self,
            scope=scope,
            kind=kind,
            status=status,
            limit=1 if resolved else limit,
            cursor=cursor,
            run_id=run_id,
            reconciliation_id=reconciliation_id,
        )
        if resolved:
            reads.update(item.id for item in page.items)
        return page

    monkeypatch.setattr(SQLiteReviews, "list", observe_pages)
    parent = await model.propose_change_set(
        decisions=decisions,
        expected_workspace_revision=(await project.get_model(name="fees")).info.revision,
        reason="Review the charges together.",
    )
    expected = Counter(receipt.case_id for receipt in proofs.values())
    assert reads == expected
    reads.clear()
    _ = await model.preview_decision(case=parent, decision=_ACCEPT)
    assert reads == expected
    reads.clear()
    _ = await model.record_decision(case=parent, decision=_ACCEPT)
    assert reads == expected
    for name, receipt in proofs.items():
        assert (await model.get_definition(name=name)).decision_ids[0] == receipt.decision_id


async def test_group_maps_a_source_to_the_exact_confirmed_preview(
    database_backend: DatabaseBackend,
) -> None:
    config = database_backend.config.model_copy(update={"model_gateway": _FreightGateway()})
    project, model = await _workspace(config)
    statement = await _statement(project, "speaker")
    draft = await model.extract_proposals(source_revisions=[statement.revision])
    alignment = await model.propose_alignment(discovery_id=draft.id)
    (source,) = (await model.list_review_cases(reconciliation_id=alignment.id)).items
    pending = await _propose_statement(model, "fee", statement)
    proof = await _statement(project, "confirmer")
    confirmed = await _confirm(model, pending, proof)
    preview = await model.preview_decision(case=pending, decision=_ACCEPT)
    target = preview.definition_changes[0].after[0]
    assert target.evidence == (*statement.evidence, *proof.evidence)

    async def group(definition: dk.Definition) -> dk.ReviewCase:
        return await model.propose_change_set(
            expected_workspace_revision=preview.workspace_revision,
            decisions=(
                dk.CaseDecision(
                    case_id=source.id,
                    expected_version=source.version,
                    decision=source.same_as(definition=definition, reason="Same freight fee."),
                ),
                dk.CaseDecision(
                    case_id=pending.id, expected_version=pending.version, decision=_ACCEPT
                ),
            ),
            reason="Approve the fee and its source mapping together.",
        )

    with pytest.raises(dk.StaleStateError, match="final planned local meaning"):
        _ = await group(replace(target, evidence=statement.evidence))
    assert await model.get_review_case(case_id=pending.id) == pending
    assert await model.get_review_case(case_id=source.id) == source

    parent = await group(target)
    impact = await model.preview_decision(case=parent, decision=_ACCEPT)
    assert impact.definition_changes[0].after == (target,)
    (mapping,) = impact.source_alignment_changes
    assert mapping.after is not None
    assert mapping.after.definition_id == target.id
    _ = await model.record_decision(case=parent, decision=_ACCEPT)

    reopened = await dk.Client(actor="editor", config=database_backend.config).get_project(
        name="estimates"
    )
    fresh = await reopened.get_model(name="fees")
    stored = await fresh.get_definition(definition_id=target.id)
    assert stored.evidence == target.evidence
    assert stored.decision_ids[0] == confirmed.decision_id
    (record,) = (await fresh.get_review_history(case_id=source.id)).items
    assert isinstance(record.action, dk.MapToDefinition)
    assert record.action.definition == stored


@pytest.mark.parametrize("restore", [False, True], ids=["revision", "restoration"])
async def test_generated_member_requiring_confirmation_cannot_reserve_a_plan(
    database_backend: DatabaseBackend, *, restore: bool
) -> None:
    project, model = await _workspace(database_backend.config)
    statement = await _statement(project, "speaker")
    proposed = dk.ProposedSupport(origin=dk.ConfirmedOrigin(statement=statement.evidence[0].id))
    builder = dk.DomainModelBuilder(model_info=model.info, authorship=AUTHOR)
    _ = builder.add_concept(name="fee", meaning=MEANING)
    _ = builder.add_concept(name="invoice", meaning="An invoice for the shipment.")
    case = await model.propose_change_plan(
        plan=builder.build_change_plan(reason="Initial definitions.")
    )
    _ = await model.record_decision(case=case, decision=_ACCEPT)
    before = await model.get_definition(name="fee")
    if restore:
        before = await _retire(model, before)
        operation = dk.RestoreDefinition(
            before=before,
            proposed_support=proposed,
            evidence=tuple(statement.evidence),
            reason="Restore.",
        )
    else:
        operation = dk.ReviseDefinition(
            before=before,
            content=dk.AuthoredContent(
                name=before.name,
                display_name=before.display_name,
                body=before.body,
                meaning=MEANING,
            ),
            proposed_support=proposed,
            evidence=tuple(statement.evidence),
            reason="Attribute the fee.",
        )
    plan = dk.ModelChangePlan(
        scope=model.scope,
        id=dk.ChangePlanId(value="confirmed"),
        expected_workspace_revision=(await project.get_model(name="fees")).info.revision,
        reason="Review the fee.",
        bindings=(before,),
        operations=(operation,),
    )
    cases = await model.list_review_cases()
    audit = await model.get_audit_history()

    with pytest.raises(dk.InvalidDecisionError, match="confirmation"):
        _ = await model.propose_change_plan(plan=plan)

    reopened = await dk.Client(actor="editor", config=database_backend.config).get_project(
        name="estimates"
    )
    fresh = await reopened.get_model(name="fees")
    assert fresh.info.revision == plan.expected_workspace_revision
    assert await fresh.list_review_cases() == cases
    assert await fresh.get_audit_history() == audit
    assert await fresh.get_definition(name="fee") == before
    _ = await fresh.prepare_publication()


async def test_group_requires_confirmation_of_pending_exception_before_reservation(
    database_backend: DatabaseBackend,
) -> None:
    project, model = await _workspace(database_backend.config)
    statement = await _statement(project, "speaker")
    amount = dk.AttributeDefinition.decimal(name="amount")
    body = dk.ConceptDefinition(attributes=(amount,))
    exception = dk.AttributionException(
        selector=dk.AttributionSelector.select(
            body=body, part=dk.AttributionPart.ATTRIBUTE, key=amount.id.value
        ),
        origin=dk.ConfirmedOrigin(statement=statement.evidence[0].id),
    )
    pending = await model.propose_definition(
        name="fee",
        meaning=MEANING,
        body=body,
        evidence=statement.evidence,
        support=dk.ProposedSupport(origin=AUTHOR, exceptions=(exception,)),
        reason="Inspect amount.",
    )

    async def group() -> dk.ReviewCase:
        builder = dk.DomainModelBuilder(model_info=(await project.get_model(name="fees")).info)
        builder.include_case(case=pending, decision=_ACCEPT)
        return await model.propose_change_plan(
            plan=builder.build_change_plan(reason="Review together.")
        )

    with pytest.raises(dk.InvalidDecisionError, match="confirmation"):
        _ = await group()
    assert await model.get_review_case(case_id=pending.id) == pending
    proof = await _statement(project, "confirmer")
    confirmed = await _confirm(model, pending, proof)
    parent = await group()
    (change,) = (await model.preview_decision(case=parent, decision=_ACCEPT)).definition_changes
    assert change.after[0].evidence == (*statement.evidence, *proof.evidence)
    assert change.after[0].support is None
    receipt = await model.record_decision(case=parent, decision=_ACCEPT)

    reopened = await dk.Client(actor="editor", config=database_backend.config).get_project(
        name="estimates"
    )
    value = await (await reopened.get_model(name="fees")).get_definition(name="fee")
    assert value.evidence == change.after[0].evidence
    assert value.decision_ids == (confirmed.decision_id, *receipt.member_decision_ids)
    assert value.support is not None
    assert value.support.exceptions == (exception,)


async def test_only_required_confirmations_on_retained_proposals_block_release(
    database_backend: DatabaseBackend,
) -> None:
    project, model = await _workspace(database_backend.config)
    case = await model.propose_definition(
        name="fee",
        meaning=MEANING,
        body=dk.ConceptDefinition(),
        support=dk.ProposedSupport(origin=AUTHOR),
        reason="Define the fee.",
    )
    pending = await model.propose_confirmation(subject=case, reason="Verify the fee.")
    unrelated = await model.propose_definition(
        name="other", meaning="Unrelated.", body=dk.ConceptDefinition(), reason="Private."
    )
    _ = await model.propose_confirmation(subject=unrelated, reason="Private request.")
    _ = await model.record_decision(case=case, decision=_ACCEPT)

    async def require_blocked() -> None:
        with pytest.raises(dk.PublicationBlockedError) as blocked:
            _ = await model.prepare_publication()
        assert {issue.code for issue in blocked.value.issues} == {"required_review_pending"}
        assert not (await model.list_versions()).items

    await require_blocked()
    _ = await model.record_decision(
        case=pending, decision=dk.RejectChanges(reason="Need more evidence.")
    )
    deferred = await model.get_review_case(case_id=pending.id)
    assert deferred.status is dk.CaseStatus.DEFERRED
    await require_blocked()

    proof = await _statement(project, "owner")
    _ = await model.record_decision(
        case=deferred,
        decision=dk.ConfirmStatement.from_statement(
            source=proof, authority="Owner", reason="Verified."
        ),
    )
    prepared = await model.prepare_publication()
    release = await model.publish(publication=prepared, version="1", reason="Verified fee.")
    assert b"Private request." not in release.serialize()


async def _check_published_fee(
    model: dk.Model,
    *,
    version: str,
    approved: dk.Definition,
    history: tuple[dk.DecisionId, ...],
    superseded: dk.IngestedSource,
) -> None:
    prepared = await model.prepare_publication()
    release = await model.publish(publication=prepared, version=version, reason="Issue fee.")
    bundle = dk.DomainModelBundle.deserialize(payload=release.serialize())
    fee = bundle.get_definition(name="fee")
    assert approved.support is not None
    assert fee.support == approved.support
    assert fee.decision_ids == (*history, *(d.id for d in approved.support.decisions))
    assert {row.id for row in bundle.publication.candidate.decision_summaries} == set(
        fee.decision_ids
    )
    assert superseded.evidence[0] not in fee.evidence
    assert await model.get_definition(name="fee") == approved


async def test_confirmed_revision_compares_the_final_proof_but_allows_restoration(
    database_backend: DatabaseBackend,
) -> None:
    project, model = await _workspace(database_backend.config)
    statement = await _statement(project, "speaker")
    proof = await _statement(project, "confirmer")
    support = dk.ProposedSupport(origin=dk.ConfirmedOrigin(statement=statement.evidence[0].id))
    initial = await _propose_statement(model, "fee", statement)
    _ = await _confirm(model, initial, proof)
    _ = await model.record_decision(case=initial, decision=_ACCEPT)
    before = await model.get_definition(name="fee")
    assert before.support is not None

    async def revision_with(source: dk.IngestedSource) -> dk.ReviewCase:
        pending = await model.propose_definition_revision(
            definition_id=before.id,
            expected_revision=before.revision,
            display_name=before.display_name,
            meaning=before.meaning,
            body=before.body,
            evidence=statement.evidence,
            support=support,
            reason="Reconfirm fee.",
        )
        _ = await _confirm(model, pending, source)
        return pending

    unchanged = await revision_with(proof)
    current = await project.get_model(name="fees")
    with pytest.raises(dk.InvalidDecisionError, match="Change the definition"):
        _ = await model.preview_decision(case=unchanged, decision=_ACCEPT)
    with pytest.raises(dk.InvalidDecisionError, match="Change the definition"):
        _ = await model.record_decision(case=unchanged, decision=_ACCEPT)
    with pytest.raises(dk.InvalidDecisionError, match="Change the definition"):
        _ = await model.propose_change_set(
            decisions=(
                dk.CaseDecision(
                    case_id=unchanged.id, expected_version=unchanged.version, decision=_ACCEPT
                ),
            ),
            expected_workspace_revision=current.info.revision,
            reason="Try the same revision in a group.",
        )
    reopened = await dk.Client(actor="approver", config=database_backend.config).get_project(
        name="estimates"
    )
    fresh = await reopened.get_model(name="fees")
    assert fresh.info.revision == current.info.revision
    assert (await fresh.get_definition_history(definition_id=before.id)).items == (before,)
    assert (await fresh.get_review_history(case_id=unchanged.id)).items == ()
    assert await fresh.get_review_case(case_id=unchanged.id) == unchanged

    other = await _statement(project, "other")
    changed = await revision_with(other)
    (change,) = (await model.preview_decision(case=changed, decision=_ACCEPT)).definition_changes
    assert change.before == (before,)
    assert change.after[0].evidence == (*statement.evidence, *other.evidence)
    assert change.after[0].support is None
    assert await fresh.get_definition(name="fee") == before
    _ = await model.record_decision(case=changed, decision=_ACCEPT)
    revised = await fresh.get_definition(name="fee")
    assert revised.evidence == change.after[0].evidence
    assert revised.support is not None
    assert revised.support.decisions[-1].before == before.support.content_digest
    assert revised.support.content_digest != before.support.content_digest
    assert revised.evidence == (*statement.evidence, *other.evidence)

    await _check_published_fee(
        fresh,
        version="revised",
        approved=revised,
        history=(before.support.decisions[-1].id,),
        superseded=proof,
    )

    retired = await _retire(model, revised)
    restore = await model.propose_definition_restoration(
        definition_id=retired.id,
        expected_revision=retired.revision,
        evidence=statement.evidence,
        support=support,
        reason="Restore fee.",
    )
    _ = await _confirm(model, restore, other)
    _ = await model.record_decision(case=restore, decision=_ACCEPT)
    restored = await fresh.get_definition(name="fee")
    assert restored.support is not None
    assert restored.support.content_digest == revised.support.content_digest
    assert restored.support.decisions != revised.support.decisions
    await _check_published_fee(
        fresh,
        version="restored",
        approved=restored,
        history=(
            before.support.decisions[-1].id,
            revised.support.decisions[-1].id,
            retired.decision_ids[-1],
        ),
        superseded=proof,
    )


async def test_member_support_uses_member_decision_and_cannot_be_edited_in_place(
    tmp_path: Path,
) -> None:
    project, model = await _workspace(dk.ClientConfiguration(base_dir=tmp_path))
    leaf = await model.propose_definition(
        name="fee",
        meaning=MEANING,
        body=dk.ConceptDefinition(),
        support=dk.ProposedSupport(origin=AUTHOR),
        reason="Local convention.",
    )
    draft = leaf.definitions[0]
    with pytest.raises(dk.InvalidDecisionError, match="corrected meaning"):
        _ = await model.preview_decision(
            case=leaf,
            decision=dk.EditDefinition(
                definition_id=draft.id,
                name=draft.name,
                display_name=draft.display_name,
                meaning="Taxes included.",
                body=draft.body,
                reason="Change tax.",
            ),
        )
    current = await project.get_model(name="fees")
    builder = dk.DomainModelBuilder(model_info=current.info)
    _ = builder.add_concept(name="other", meaning="Another definition.")
    builder.include_case(case=leaf, decision=_ACCEPT)
    parent = await current.propose_change_plan(
        plan=builder.build_change_plan(reason="Inspect together.")
    )
    receipt = await current.record_decision(case=parent, decision=_ACCEPT)
    value = await model.get_concept(name="fee")
    assert value.support is not None
    (decision,) = value.support.decisions
    assert decision.case_id == leaf.id
    assert decision.id in receipt.member_decision_ids
    assert decision.id != receipt.decision_id
    assert (await model.get_concept(name="other")).support is None


async def test_competing_approvals_preserve_one_review_and_retry_identity(
    database_backend: DatabaseBackend,
) -> None:
    _, model = await _workspace(database_backend.config)
    competitor = await (
        await dk.Client(actor="competitor", config=database_backend.config).get_project(
            name="estimates"
        )
    ).get_model(name="fees")
    case = await model.propose_definition(
        name="fee",
        meaning=MEANING,
        body=dk.ConceptDefinition(),
        support=dk.ProposedSupport(origin=AUTHOR),
        reason="Local convention.",
        idempotency_key="draft",
    )
    with pytest.raises(dk.IdempotencyConflictError):
        _ = await model.propose_definition(
            name="fee",
            meaning=MEANING,
            body=dk.ConceptDefinition(),
            support=dk.ProposedSupport(origin=replace(AUTHOR, reason="Other.")),
            reason="Local convention.",
            idempotency_key="draft",
        )

    async def accept(client: dk.Model) -> dk.DecisionId | None:
        try:
            return (await client.record_decision(case=case, decision=_ACCEPT)).decision_id
        except dk.StaleStateError:
            return None

    results = await asyncio.gather(accept(model), accept(competitor))
    assert results.count(None) == 1
    inspected = await competitor.get_concept(name="fee")
    assert inspected.support is not None
    assert inspected.support.decisions[0].id in results
    assert len((await model.get_review_history(case_id=case.id)).items) == 1


async def test_rejected_plan_with_workspace_only_support_cannot_pass_wire_preparation(
    tmp_path: Path,
) -> None:
    project, model = await _workspace(dk.ClientConfiguration(base_dir=tmp_path))
    leaf = await model.propose_definition(
        name="fee",
        meaning=MEANING,
        body=dk.ConceptDefinition(),
        reason="First draft.",
    )
    _ = await model.record_decision(case=leaf, decision=_ACCEPT)
    before = await model.get_definition(name="fee")
    revision = dk.ReviseDefinition(
        before=before,
        content=dk.AuthoredContent(
            name="fee", display_name="Fee", body=before.body, meaning="Net fee."
        ),
        proposed_support=dk.ProposedSupport(origin=AUTHOR),
        reason="New scope.",
    )
    plan = dk.ModelChangePlan(
        scope=model.scope,
        id=dk.ChangePlanId(value="change"),
        expected_workspace_revision=(await project.get_model(name="fees")).info.revision,
        reason="Try a revision.",
        bindings=(before,),
        operations=(revision,),
    )
    group = await model.propose_change_plan(plan=plan)
    _ = await model.record_decision(case=group, decision=dk.RejectChanges(reason="Declined."))
    assert await model.get_definition(name="fee") == before
    with pytest.raises(dk.PublicationBlockedError) as caught:
        _ = await model.prepare_publication()
    assert "missing_reviewed_support" in {item.code for item in caught.value.issues}


@pytest.mark.parametrize("restore", [False, True])
async def test_proposal_snapshots_citations_once_for_replay(
    tmp_path: Path, *, restore: bool
) -> None:
    project, model = await _workspace(dk.ClientConfiguration(base_dir=tmp_path))
    leaf = await model.propose_definition(
        name="fee", meaning=MEANING, body=dk.ConceptDefinition(), reason="Original."
    )
    _ = await model.record_decision(case=leaf, decision=_ACCEPT)
    inspected = await model.get_definition(name="fee")
    if restore:
        inspected = await _retire(model, inspected)
    source = await _statement(project, "speaker")
    proposed = dk.ProposedSupport(origin=dk.ConfirmedOrigin(statement=source.evidence[0].id))

    class ReadOnce(list[dk.Evidence]):
        @override
        def __iter__(self) -> Iterator[dk.Evidence]:
            snapshot = self.copy()
            self.clear()
            return iter(snapshot)

    async def submit(citations: Sequence[dk.Evidence]) -> dk.ReviewCase:
        if restore:
            return await model.propose_definition_restoration(
                definition_id=inspected.id,
                expected_revision=inspected.revision,
                reason="Restore.",
                support=proposed,
                evidence=citations,
                idempotency_key="restore",
            )
        return await model.propose_definition_revision(
            definition_id=inspected.id,
            expected_revision=inspected.revision,
            meaning="Updated.",
            body=inspected.body,
            display_name=inspected.display_name,
            support=proposed,
            evidence=citations,
            reason="Update.",
            idempotency_key="revision",
        )

    pending = await submit(ReadOnce(source.evidence))
    assert pending.definitions[0].evidence == source.evidence
    assert await submit(source.evidence) == pending
    with pytest.raises(dk.IdempotencyConflictError):
        _ = await submit(())


async def test_citation_patch_preserves_limits_and_requires_the_entire_new_group(
    tmp_path: Path,
) -> None:
    project, model = await _workspace(dk.ClientConfiguration(base_dir=tmp_path))
    earlier = await _statement(project, "earlier")
    revised = await _statement(project, "amendment")
    citations = (*earlier.evidence, *revised.evidence)
    witnesses = tuple(
        dk.EvidenceWitness.cite(evidence=item, meaning=MEANING, role=dk.WitnessRole.DIRECT)
        for item in citations
    )
    limit = dk.Qualification(kind=dk.QualificationKind.CONDITION, clause="Domestic shipments.")
    support = dk.ProposedSupport(
        origin=dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED),
        qualifications=(limit,),
        evidence=(dk.WitnessGroup(witnesses=witnesses[:1]),),
    )
    case = await model.propose_definition(
        name="charge",
        meaning=MEANING,
        body=dk.ConceptDefinition(),
        reason="Check the shipment charge.",
        support=support,
        evidence=earlier.evidence,
    )
    patch = dk.EditDefinition(
        target=case.definitions[0],
        citation_groups=(dk.WitnessGroup(witnesses=witnesses),),
        evidence=citations,
        reason="Read the schedule and amendment together.",
    )
    with pytest.raises(ValueError, match="incomplete_witness_group"):
        _ = await model.record_decision(
            case=case,
            decision=replace(patch, evidence=tuple(revised.evidence)),
        )
    impact = await model.preview_decision(case=case, decision=patch)
    assert impact.closure is not None
    (proposed,) = impact.closure.support
    assert proposed.qualifications == (limit,)
    assert proposed.evidence == patch.citation_groups
    assert not (await model.get_review_history(case_id=case.id)).items
    _ = await model.record_decision(preview=impact)
    current = await model.get_definition(name="charge")
    assert current.support is not None
    assert current.support.qualifications == (limit,)
    assert current.support.evidence == patch.citation_groups
    assert current.evidence == citations
