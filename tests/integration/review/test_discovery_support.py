"""Verify discovery attribution through the public SDK with scripted inference."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk
from tests.support.discovery.charge_review import charge_review
from tests.support.discovery.create_discovery_workspace import create_discovery_workspace
from tests.support.discovery.v23_gateway import V23Gateway
from tests.support.modeling.attribution import AUTHOR

if TYPE_CHECKING:
    from pathlib import Path

    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]
_ACCEPT = dk.AcceptChanges(reason="Checked the source.")
_MEANING = "A lookup code for a provision."


def _group(
    citation: dk.Evidence, selector: dk.AttributionSelector | None = None
) -> dk.WitnessGroup:
    witness = dk.EvidenceWitness.cite(
        evidence=citation, meaning=_MEANING, role=dk.WitnessRole.DIRECT, selector=selector
    )
    return dk.WitnessGroup(witnesses=(witness,))


async def test_proposal_binds_the_run_and_its_citation_before_reserving_the_name(
    database_backend: DatabaseBackend, tmp_path: Path
) -> None:
    config = database_backend.config
    gateway = V23Gateway(malformed=True)
    model, source = await create_discovery_workspace(path=tmp_path, gateway=gateway, config=config)
    failed = await model.discover(sources=(source,))
    assert failed.status is dk.RunStatus.FAILED
    gateway.malformed = False
    run = await model.discover(sources=(source,))
    (discovered,) = (await model.list_review_cases(run_id=run.id)).items
    (citation,) = discovered.evidence
    project = await dk.Client(actor="editor", config=config).get_project(name="recruitment")
    offline = await project.get_model(name="locators")
    unrelated = await project.ingest_source(
        name="other",
        source=dk.Statement(
            text="A different code.",
            speaker=dk.Person(id=dk.PersonId(value="other"), name="Ari", role="Developer"),
            context="Other codes",
            form=dk.StatementForm.QUOTATION,
            intent=dk.StatementIntent.ASSERTION,
        ),
    )

    async def submit(run_id: dk.DiscoveryRunId, item: dk.Evidence) -> dk.ReviewCase:
        return await offline.propose_definition(
            name="lookup",
            body=dk.ConceptDefinition(),
            meaning=_MEANING,
            evidence=(item,),
            support=dk.ProposedSupport(
                origin=dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED, run_id=run_id),
                evidence=(_group(item),),
            ),
            reason="Use the inspected run.",
            idempotency_key="submit",
        )

    with pytest.raises(dk.InvalidDecisionError, match="discovery run"):
        _ = await submit(dk.DiscoveryRunId(value="unknown"), citation)
    with pytest.raises(dk.InvalidDecisionError, match="completed discovery run"):
        _ = await submit(failed.id, citation)
    with pytest.raises(dk.InvalidDecisionError, match="discovery run"):
        _ = await submit(run.id, unrelated.evidence[0])
    assert (await model.list_review_cases()).items == (discovered,)

    pending = await submit(run.id, citation)
    assert pending.run_id == run.id
    assert pending.proposal_ids == discovered.proposal_ids
    assert (await model.list_review_cases(run_id=run.id, kind=dk.CaseKind.PROPOSAL)).items == (
        pending,
    )
    _ = await offline.record_decision(case=pending, decision=_ACCEPT)
    approved = await model.get_definition(name="lookup")
    assert approved.support is not None
    assert approved.support.origin == dk.SourcedOrigin(
        basis=dk.EvidenceBasis.DOCUMENTED, run_id=run.id
    )
    assert approved.evidence == (citation,)
    assert await submit(run.id, citation) == pending

    prepared = await offline.prepare_publication()
    released = await offline.publish(publication=prepared, version="1", reason="Publish lookup.")
    archive = dk.DomainModelBundle.deserialize(payload=released.serialize())
    (scope,) = archive.publication.candidate.discovery_scopes
    assert scope.run_id == run.id
    assert scope.proposals == discovered.proposal_ids
    assert scope.retained == ((approved.id, approved.revision),)
    assert archive.content.source_alignments == ()
    assert archive.get_definition(name="lookup").support == approved.support


async def test_manual_witness_cannot_select_an_ambiguous_occurrence(tmp_path: Path) -> None:
    workspace = await charge_review(tmp_path)
    citation = workspace.cases["estimate"].evidence[0]
    assert citation in workspace.cases["final-charge"].evidence
    model = workspace.model
    origin = dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED, run_id=workspace.run.id)

    with pytest.raises(dk.InvalidDecisionError, match="ambiguous"):
        _ = await model.propose_definition(
            name="lookup",
            body=dk.ConceptDefinition(),
            meaning=_MEANING,
            evidence=(citation,),
            support=dk.ProposedSupport(origin=origin, evidence=(_group(citation),)),
            reason="Use a citation shared by multiple proposals.",
        )

    assert not (await model.list_review_cases(kind=dk.CaseKind.PROPOSAL)).items


async def test_revision_and_generated_restoration_bind_a_scoped_discovery_witness(
    tmp_path: Path,
) -> None:
    model, source = await create_discovery_workspace(path=tmp_path, gateway=V23Gateway())
    run = await model.discover(sources=(source,))
    (discovered,) = (await model.list_review_cases(run_id=run.id)).items
    (citation,) = discovered.evidence
    code = dk.AttributeDefinition.string(name="code")
    body = dk.ConceptDefinition(attributes=(code,))
    initial = await model.propose_definition(
        name="lookup", body=body, meaning=_MEANING, reason="Initial proposal."
    )
    _ = await model.record_decision(case=initial, decision=_ACCEPT)
    before = await model.get_definition(name="lookup")
    selector = dk.AttributionSelector.select(
        body=body, part=dk.AttributionPart.ATTRIBUTE, key=code.id.value
    )
    support = dk.ProposedSupport(
        origin=AUTHOR,
        exceptions=(
            dk.AttributionException(
                selector=selector,
                origin=dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED, run_id=run.id),
                evidence=(_group(citation, selector),),
            ),
        ),
    )

    async def revise(proposed: dk.ProposedSupport) -> dk.ReviewCase:
        return await model.propose_definition_revision(
            definition_id=before.id,
            expected_revision=before.revision,
            display_name=before.display_name,
            meaning=before.meaning,
            body=body,
            support=proposed,
            evidence=(citation,),
            reason="Attribute the code.",
        )

    other = await model.discover(sources=(source,))
    mixed = replace(
        support,
        origin=dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED, run_id=other.id),
        evidence=(_group(citation),),
    )
    with pytest.raises(dk.InvalidDecisionError, match="one discovery run"):
        _ = await revise(mixed)
    assert not (await model.list_review_cases(kind=dk.CaseKind.DEFINITION_REVISION)).items

    revision = await revise(support)
    assert revision.run_id == run.id
    assert revision.proposal_ids == discovered.proposal_ids
    _ = await model.record_decision(case=revision, decision=_ACCEPT)
    revised = await model.get_definition(name="lookup")
    retirement = await model.propose_definition_retirement(
        definition_id=revised.id,
        expected_revision=revised.revision,
        reason="Withdraw.",
    )
    receipt = await model.record_decision(case=retirement, decision=_ACCEPT)
    retired = await model.get_definition(name="lookup")
    restore = dk.RestoreDefinition(
        before=retired, proposed_support=support, evidence=(citation,), reason="Restore code."
    )
    plan = dk.ModelChangePlan(
        scope=model.scope,
        id=dk.ChangePlanId(value="restore"),
        expected_workspace_revision=receipt.workspace_revision,
        bindings=(retired,),
        operations=(restore,),
        reason="Review the restoration.",
    )
    parent = await model.propose_change_plan(plan=plan)
    member = await model.get_review_case(case_id=parent.generated_member_case_ids[0])
    assert member.run_id == run.id
    assert member.proposal_ids == discovered.proposal_ids
    _ = await model.record_decision(case=parent, decision=_ACCEPT)
    value = await model.get_definition(name="lookup")
    assert value.support is not None
    assert value.support.exceptions == support.exceptions


async def test_correction_is_a_patch_to_exact_inspected_support(tmp_path: Path) -> None:
    model, source = await create_discovery_workspace(path=tmp_path, gateway=V23Gateway())
    run = await model.discover(sources=(source,))
    (occurrence,) = (await model.list_review_cases(run_id=run.id)).items
    (citation,) = occurrence.evidence
    proposal = dk.ProposedSupport(
        origin=dk.SourcedOrigin(basis=dk.EvidenceBasis.DOCUMENTED, run_id=run.id),
        evidence=(_group(citation),),
    )
    case = await model.propose_definition(
        name="charge",
        meaning=_MEANING,
        body=dk.ConceptDefinition(),
        aliases=("fee",),
        support=proposal,
        evidence=(citation,),
        reason="Review the fee.",
    )
    condition = dk.Qualification(
        kind=dk.QualificationKind.CONDITION, clause="Excludes applicable taxes."
    )
    edit = dk.EditDefinition(
        target=case.definitions[0], qualifications=(condition,), reason="Scope tax treatment."
    )
    preview = await model.preview_decision(case=case, decision=edit)
    assert preview.closure is not None
    assert preview.closure.support == (replace(proposal, qualifications=(condition,)),)
    disputed = replace(
        edit, qualifications=(replace(condition, kind=dk.QualificationKind.CONTESTED),)
    )
    conflicted = await model.preview_decision(case=case, decision=disputed)
    assert "unresolved_support" in {blocker.code for blocker in conflicted.blockers}
    with pytest.raises(dk.InvalidDecisionError):
        _ = await model.record_decision(preview=conflicted)
    receipt = await model.record_decision(preview=preview, idempotency_key="qualified")
    value = await model.get_definition(name="charge")
    assert value.aliases == ("fee",)
    assert value.evidence == (citation,)
    assert value.support is not None
    assert value.support.qualifications == (condition,)
    assert value.support.decisions[0].id == receipt.decision_id
    assert (
        await model.record_decision(case=case, decision=edit, idempotency_key="qualified")
        == receipt
    )
