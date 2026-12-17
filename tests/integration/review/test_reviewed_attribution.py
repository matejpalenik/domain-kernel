"""Authority attaches only at actual review, including grouped review and confirmations."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING, override

import pytest

import domain_kernel as dk
from tests.support.modeling.attribution import AT, AUTHOR, MEANING

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence
    from pathlib import Path

    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]
_ACCEPT = dk.Accept(reason="Checked the supporting assertions.")


async def _workspace(config: dk.ClientConfiguration) -> tuple[dk.Project, dk.Model]:
    project = await dk.Client(config=config).create_project(actor="editor", name="estimates")
    model = await project.create_model(
        actor="editor", name="fees", kind=dk.ModelKind.PROPOSED, description="Costs."
    )
    return project, model


async def _statement(project: dk.Project, name: str) -> dk.IngestedSource:
    return await project.ingest_source(
        actor="recorder",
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


async def test_confirmation_requires_independent_evidence_and_current_approval(
    tmp_path: Path,
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    project, model = await _workspace(config)
    statement = await _statement(project, "speaker")
    proof = await _statement(project, "confirmer")
    origin = dk.ConfirmedOrigin(statement=statement.evidence[0].id)
    pending = await model.propose_definition(
        actor="editor",
        name="fee",
        meaning=MEANING,
        body=dk.ConceptDefinition(),
        evidence=statement.evidence,
        support=dk.ProposedSupport(origin=origin),
        reason="Inspect the statement.",
    )
    with pytest.raises(dk.InvalidDecisionError, match="current confirmation"):
        _ = await model.decide_review(actor="approver", case=pending, decision=_ACCEPT)
    assert (await model.get_review_history(case_id=pending.id)).items == ()
    confirmation = await model.propose_confirmation(
        actor="editor", subject=pending, reason="Seek proof."
    )
    with pytest.raises(dk.InvalidDecisionError, match="separately"):
        _ = await model.decide_review(
            actor="reviewer",
            case=confirmation,
            decision=dk.ConfirmStatement.from_statement(
                source=statement, authority="Owner", reason="Same."
            ),
        )
    _ = await model.decide_review(
        actor="reviewer",
        case=confirmation,
        decision=dk.Reject(reason="Proof requested."),
    )
    confirmation = await model.get_review_case(case_id=confirmation.id)
    assert confirmation.status is dk.CaseStatus.DEFERRED
    confirmed = await model.decide_review(
        actor="reviewer",
        case=confirmation,
        decision=dk.ConfirmStatement.from_statement(
            source=proof, authority="Owner", reason="Independent."
        ),
    )
    assert (await model.get_review_case(case_id=pending.id)).status is dk.CaseStatus.PENDING
    accepted = await model.decide_review(actor="approver", case=pending, decision=_ACCEPT)
    fresh = await (await dk.Client(config=config).get_project(name="estimates")).get_model(
        name="fees"
    )
    inspected = await fresh.get_concept(name="fee")
    assert inspected.support is not None
    assert inspected.support.origin == origin
    assert inspected.basis is dk.EvidenceBasis.STATEMENT
    assert inspected.evidence == (*statement.evidence, *proof.evidence)
    assert inspected.decision_ids == (confirmed.decision_id, accepted.decision_id)
    assert tuple(item.actor for item in inspected.support.decisions) == ("reviewer", "approver")
    changed = await fresh.propose_definition_revision(
        actor="editor",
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
        _ = await fresh.decide_review(actor="approver", case=changed, decision=_ACCEPT)
    assert await fresh.get_concept(name="fee") == inspected


async def test_member_support_uses_member_decision_and_cannot_be_edited_in_place(
    tmp_path: Path,
) -> None:
    project, model = await _workspace(dk.ClientConfiguration(base_dir=tmp_path))
    leaf = await model.propose_definition(
        actor="editor",
        name="fee",
        meaning=MEANING,
        body=dk.ConceptDefinition(),
        support=dk.ProposedSupport(origin=AUTHOR),
        reason="Local convention.",
    )
    draft = leaf.definitions[0]
    with pytest.raises(dk.InvalidDecisionError, match="corrected meaning"):
        _ = await model.preview_changes(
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
        actor="editor", plan=builder.build_change_plan(reason="Inspect together.")
    )
    receipt = await current.decide_review(actor="reviewer", case=parent, decision=_ACCEPT)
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
        await dk.Client(config=database_backend.config).get_project(name="estimates")
    ).get_model(name="fees")
    case = await model.propose_definition(
        actor="editor",
        name="fee",
        meaning=MEANING,
        body=dk.ConceptDefinition(),
        support=dk.ProposedSupport(origin=AUTHOR),
        reason="Local convention.",
        idempotency_key="draft",
    )
    with pytest.raises(dk.IdempotencyConflictError):
        _ = await model.propose_definition(
            actor="editor",
            name="fee",
            meaning=MEANING,
            body=dk.ConceptDefinition(),
            support=dk.ProposedSupport(origin=replace(AUTHOR, reason="Other.")),
            reason="Local convention.",
            idempotency_key="draft",
        )

    async def accept(client: dk.Model, actor: str) -> dk.DecisionId | None:
        try:
            return (
                await client.decide_review(actor=actor, case=case, decision=_ACCEPT)
            ).decision_id
        except dk.StaleStateError:
            return None

    results = await asyncio.gather(accept(model, "one"), accept(competitor, "two"))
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
        actor="editor",
        name="fee",
        meaning=MEANING,
        body=dk.ConceptDefinition(),
        reason="First draft.",
    )
    _ = await model.decide_review(actor="reviewer", case=leaf, decision=_ACCEPT)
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
    group = await model.propose_change_plan(actor="editor", plan=plan)
    _ = await model.decide_review(
        actor="reviewer", case=group, decision=dk.Reject(reason="Declined.")
    )
    assert await model.get_definition(name="fee") == before
    with pytest.raises(dk.PublicationBlockedError) as caught:
        _ = await model.prepare_publication(actor="editor")
    assert "support_requires_wire_2" in {item.code for item in caught.value.issues}


@pytest.mark.parametrize("restore", [False, True])
async def test_proposal_snapshots_citations_once_for_replay(
    tmp_path: Path, *, restore: bool
) -> None:
    project, model = await _workspace(dk.ClientConfiguration(base_dir=tmp_path))
    leaf = await model.propose_definition(
        actor="editor", name="fee", meaning=MEANING, body=dk.ConceptDefinition(), reason="Original."
    )
    _ = await model.decide_review(actor="reviewer", case=leaf, decision=_ACCEPT)
    inspected = await model.get_definition(name="fee")
    if restore:
        retirement = await model.propose_definition_retirement(
            actor="editor",
            definition_id=inspected.id,
            expected_revision=inspected.revision,
            reason="Withdraw.",
        )
        _ = await model.decide_review(actor="reviewer", case=retirement, decision=_ACCEPT)
        inspected = await model.get_definition(name="fee")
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
                actor="editor",
                definition_id=inspected.id,
                expected_revision=inspected.revision,
                reason="Restore.",
                support=proposed,
                evidence=citations,
                idempotency_key="restore",
            )
        return await model.propose_definition_revision(
            actor="editor",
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
