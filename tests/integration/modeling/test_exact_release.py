"""Publish and reopen a real reviewed model through the public SDK."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

import domain_kernel as dk

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def test_release_preserves_only_the_reviewed_manual_subject(tmp_path: Path) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    project = await dk.Client(actor="developer", config=config).create_project(name="delivery")
    model = await project.create_model(
        name="costs", kind=dk.ModelKind.OBSERVED, description="Costs."
    )
    case = await model.propose_definition(
        name="estimate",
        body=dk.ConceptDefinition(),
        meaning="Estimate.",
        reason="Publish the estimate.",
        support=dk.ProposedSupport(
            origin=dk.AuthoredOrigin(
                actor="developer", at=datetime.now(UTC), reason="Specify the estimate.", intent=True
            ),
        ),
    )
    result = await model.record_decision(
        case=case, decision=dk.AcceptChanges(reason="Accept the estimate.")
    )
    _ = await model.propose_definition(
        name="unrelated",
        body=dk.ConceptDefinition(),
        meaning="Private case.",
        reason="PRIVATE MARKER",
    )
    prepared = await model.prepare_publication()
    released = await model.publish(publication=prepared, version="41", reason="Publish.")
    payload = released.serialize()
    assert b"PRIVATE MARKER" not in payload
    bundle = dk.DomainModelBundle.deserialize(payload=payload)
    assert bundle.schema_version == "2.0"
    assert bundle.publication.candidate.content_hash == prepared.candidate.content_hash
    assert bundle.publication.candidate.discovery_scopes == ()
    assert [item.id for item in bundle.publication.candidate.decision_summaries] == [
        result.decision_id
    ]
    assert (
        bundle.content.definitions[0].support
        == (await model.get_definition(name="estimate")).support
    )
    assert bundle.serialize() == payload
    receipt = await model.export(bundle=released, idempotency_key="default")
    assert (tmp_path / ".domain-kernel" / "artifacts" / receipt.key).read_bytes() == payload
    assert await model.export(bundle=released, idempotency_key="default") == receipt
    assert (await dk.Client(actor="developer", config=config).inspect_database()).status == "ready"


async def test_named_publisher_and_workspace_minimum(tmp_path: Path) -> None:
    config = dk.ClientConfiguration(
        base_dir=tmp_path, authorization=dk.AuthorizationPolicy(require_explicit_actor=True)
    )
    with pytest.raises(dk.AuthorizationError):
        _ = dk.Client(config=config)
    with pytest.raises(ValueError, match="explicit actor"):
        _ = dk.AuthorizationPolicy(require_publication_authorization=True)
    client = dk.Client(actor="Alice", config=config)
    _ = await client.create_project(name="delivery")
    with pytest.raises(dk.AuthorizationError):
        _ = await dk.Client(config=dk.ClientConfiguration(base_dir=tmp_path)).get_project(
            name="delivery"
        )


async def test_authorization_observed_in_transaction_and_replay(tmp_path: Path) -> None:
    config = dk.ClientConfiguration(
        base_dir=tmp_path,
        authorization=dk.AuthorizationPolicy(
            require_explicit_actor=True, require_publication_authorization=True
        ),
    )
    admin = dk.PublicationAuthority(config=config)
    project = await dk.Client(config=config, actor="author").create_project(name="delivery")
    model = await project.create_model(
        name="costs", kind=dk.ModelKind.OBSERVED, description="Costs."
    )
    case = await model.propose_definition(
        name="charge",
        meaning="Cost.",
        body=dk.ConceptDefinition(),
        reason="Define charge.",
        support=dk.ProposedSupport(
            origin=dk.AuthoredOrigin(
                actor="author", at=datetime.now(UTC), reason="Define charge.", intent=True
            )
        ),
    )
    _ = await model.record_decision(case=case, decision=dk.AcceptChanges(reason="Accept."))
    publisher = await (
        await dk.Client(config=config, actor="publisher").get_project(name="delivery")
    ).get_model(name="costs")
    prepared = await publisher.prepare_publication()
    digest = prepared.preparation_hash
    assert digest is not None
    grant = dk.PublicationAuthorization(
        id="authorization",
        revision=1,
        actor="publisher",
        scope=model.scope,
        preparation_hash=digest,
        version="42",
        policy_revision=prepared.policy_revision,
    )

    async def publish(approval: dk.PublicationAuthorization | None) -> dk.DomainModelBundle:
        return await publisher.publish(
            publication=prepared,
            version="42",
            reason="Issue.",
            approval=approval,
            idempotency_key="publish",
        )

    with pytest.raises(dk.AuthorizationError):
        _ = await publish(None)
    with pytest.raises(dk.AuthorizationError):
        _ = await publish(grant)
    await admin.register(approval=grant)
    await admin.withdraw(approval=grant)
    with pytest.raises(dk.AuthorizationError):
        _ = await publish(grant)
    assert not (await model.list_versions()).items
    expired = replace(grant, revision=2, expires_at=datetime.now(UTC))
    await admin.register(approval=expired)
    with pytest.raises(dk.AuthorizationError):
        _ = await publish(expired)
    valid = replace(grant, revision=3)
    await admin.register(approval=valid)
    for wrong in (
        replace(valid, actor="other"),
        replace(valid, scope=replace(model.scope, model_id=dk.ModelId(value="elsewhere"))),
        replace(valid, preparation_hash=dk.ContentHash(value="sha256:" + "0" * 64)),
        replace(valid, version="43"),
        replace(valid, policy_revision=2),
        grant,
    ):
        with pytest.raises(dk.AuthorizationError):
            _ = await publish(wrong)
    release = await publish(valid)
    assert release.approval.actor == "publisher"
    await admin.withdraw(approval=valid)
    assert (await publish(valid)).serialize() == release.serialize()
    with pytest.raises(dk.IdempotencyConflictError):
        _ = await publish(grant)
    assert (await publisher.list_versions()).items == (release.model_version,)
    assert (await dk.Client(config=config, actor="publisher").inspect_database()).status == "ready"


async def test_support_only_revision_is_inspectable_and_requires_a_new_preparation(
    tmp_path: Path,
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    project = await dk.Client(config=config).create_project(name="delivery")
    model = await project.create_model(
        kind=dk.ModelKind.OBSERVED, name="freight", description="Estimates."
    )
    origin = dk.AuthoredOrigin(
        actor="owner", at=datetime.now(UTC), intent=True, reason="Set a convention."
    )
    case = await model.propose_definition(
        name="estimate",
        body=dk.ConceptDefinition(),
        meaning="A freight estimate.",
        support=dk.ProposedSupport(origin=origin),
        reason="Price freight.",
    )
    _ = await model.record_decision(case=case, decision=dk.AcceptChanges(reason="Verified."))
    original = await model.prepare_publication()
    first = await model.publish(publication=original, version="first", reason="Issue the estimate.")
    before = first.serialize()
    assert first.approval.actor == "local:default"
    stale = await model.prepare_publication()
    current = await model.get_concept(name="estimate")
    draft = await model.draft_changes()
    limit = dk.Qualification(kind=dk.QualificationKind.CONDITION, clause="Domestic only.")
    draft.revise_support(
        definition=current,
        support=dk.ProposedSupport(origin=origin, qualifications=(limit,)),
        evidence=(),
    )
    change = await model.submit_changes(draft=draft, reason="Limit territory.")
    _ = await model.record_decision(case=change, decision=dk.AcceptChanges(reason="Domestic only."))
    with pytest.raises(dk.StaleStateError):
        _ = await model.publish(publication=stale, version="second", reason="Approved.")
    qualified = await model.prepare_publication()
    assert qualified.candidate.content_hash != original.candidate.content_hash
    assert qualified.preparation_hash != stale.preparation_hash
    second = await model.publish(publication=qualified, version="second", reason="Approved.")
    changes = await model.diff(before=first, after=second)
    (revision,) = changes.changes
    assert revision.before[0].body == revision.after[0].body
    assert revision.after[0].support is not None
    assert revision.after[0].support.qualifications == (limit,)
    assert changes.after_decision_summaries == second.publication.candidate.decision_summaries
    assert changes.before_decision_summaries == first.publication.candidate.decision_summaries
    assert (await model.get_version(version=first.version)).serialize() == before
