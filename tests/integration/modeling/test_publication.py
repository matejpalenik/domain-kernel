"""Verify reviewed releases across independent workspace handles."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from typing import TYPE_CHECKING

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from domain_kernel import (
    AcceptChanges,
    AuditAction,
    AuditResource,
    AuthoredOrigin,
    Client,
    ConceptDefinition,
    IdempotencyConflictError,
    ModelKind,
    ProposedSupport,
    PublicationBlockedError,
    StaleStateError,
)
from domain_kernel.configuration import PublicationPolicy
from domain_kernel.modeling.infrastructure.sqlite_publications import SQLitePublications
from domain_kernel.publication.domain.errors.version_exists_error import VersionExistsError
from domain_kernel.shared.errors.scope_mismatch_error import ScopeMismatchError
from domain_kernel.shared.infrastructure.persistence.repositories import sqlalchemy_audit_repository
from domain_kernel.shared.infrastructure.persistence.repositories import (
    sqlalchemy_idempotency_repository as idempotency,
)

if TYPE_CHECKING:
    from domain_kernel import DomainModelBundle, PreparedPublication
    from domain_kernel.modeling.api.model import Model
    from domain_kernel.shared.application.idempotency.invocation import Invocation
    from domain_kernel.shared.application.idempotency.lease import Lease
    from domain_kernel.shared.application.idempotency.operation_outcome import OperationOutcome
    from domain_kernel.shared.domain.entities.audit_record import AuditRecord
    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def _review_concept(*, model: Model, name: str) -> None:
    case = await model.propose_definition(
        name=name,
        support=ProposedSupport(
            origin=AuthoredOrigin(
                actor="author", at=datetime.now(UTC), reason="Define this role.", intent=True
            )
        ),
        meaning="A role in recruitment.",
        body=ConceptDefinition(),
        reason="Add a recruitment role.",
    )
    _ = await model.record_decision(
        case=case,
        decision=AcceptChanges(reason="Role agreed."),
    )


async def test_preparation_and_exact_releases_replay_across_clients(
    database_backend: DatabaseBackend,
) -> None:
    config = database_backend.config
    project = await Client(actor="owner", config=config).create_project(name="recruitment")
    model = await project.create_model(
        name="observed",
        kind=ModelKind.OBSERVED,
        description="Recruitment.",
    )
    case = await model.propose_definition(
        support=ProposedSupport(
            origin=AuthoredOrigin(
                actor="owner", at=datetime.now(UTC), reason="Define the provider.", intent=True
            )
        ),
        name="provider",
        meaning="The provider.",
        body=ConceptDefinition(),
        reason="Review the provider role.",
    )
    with pytest.raises(PublicationBlockedError) as caught:
        _ = await model.prepare_publication(idempotency_key="blocked")
    blocked = caught.value.publication
    assert blocked is not None
    assert caught.value.issues is blocked.blockers
    assert not blocked.ready
    assert (await model.list_publications()).items == (blocked,)
    assert await model.get_publication(publication_id=blocked.id) == blocked
    with pytest.raises(PublicationBlockedError):
        _ = await model.publish(
            publication=blocked,
            version="1.0.0",
            reason="Release.",
        )

    _ = await model.record_decision(
        case=case,
        decision=AcceptChanges(reason="Provider agreed."),
    )
    reopened_project = await Client(actor="owner", config=config).get_project(name=project.name)
    reopened = await reopened_project.get_model(name=model.info.name)
    with pytest.raises(PublicationBlockedError) as replay:
        _ = await reopened.prepare_publication(idempotency_key="blocked")
    assert replay.value.publication == blocked
    prepared = await reopened.prepare_publication(idempotency_key="ready")
    assert prepared.ready
    assert (await model.list_versions()).items == ()
    inspected = await model.get_publication(publication_id=prepared.id)
    first = await model.publish(
        publication=inspected,
        version="1.0.0",
        reason="Release.",
        idempotency_key="first",
    )
    assert first.approval.actor == "owner"
    assert first.approval.reason == "Release."
    assert first.approval.candidate_hash == prepared.candidate.content_hash
    assert first.publication.id == inspected.id
    assert first.preparation_hash == inspected.preparation_hash

    await _review_concept(model=reopened, name="deployer")
    assert await model.prepare_publication(idempotency_key="ready") == prepared
    assert (
        await reopened.publish(
            publication=prepared,
            version="1.0.0",
            reason="Release.",
            idempotency_key="first",
        )
        == first
    )
    other = await (
        await Client(actor="other", config=config).get_project(name=project.name)
    ).get_model(name=model.info.name)
    with pytest.raises(IdempotencyConflictError):
        _ = await other.publish(
            publication=prepared,
            version="1.0.0",
            reason="Release.",
            idempotency_key="first",
        )
    with pytest.raises(StaleStateError):
        _ = await reopened.publish(
            publication=prepared,
            version="1.1.0",
            reason="Release.",
        )
    revised = await reopened.prepare_publication()
    with pytest.raises(VersionExistsError):
        _ = await reopened.publish(
            publication=revised,
            version="1.0.0",
            reason="Duplicate.",
        )
    second = await reopened.publish(
        publication=revised,
        version="1.1.0",
        reason="Release the deployer.",
    )
    assert await reopened.get_version(version="1.0.0") == first
    await _version_pages(model, first, second)
    assert (
        await reopened.publish(
            publication=prepared, version="1.0.0", reason="Release.", idempotency_key="first"
        )
        == first
    )
    await _compare_releases(model, first, second, revised)


async def _version_pages(model: Model, first: DomainModelBundle, second: DomainModelBundle) -> None:
    page = await model.list_versions(limit=1)
    assert page.items == (first.model_version,)
    assert page.next_cursor is not None
    assert (await model.list_versions(limit=1, cursor=page.next_cursor)).items == (
        second.model_version,
    )


async def _compare_releases(
    model: Model, first: DomainModelBundle, second: DomainModelBundle, revised: PreparedPublication
) -> None:
    audit = await model.get_audit_history()
    assert tuple(item.actor for item in audit.items if item.action is AuditAction.PUBLISH) == (
        "owner",
        "owner",
    )
    assert await model.diff(before=first, after=second) == await model.diff(
        before=first.model_version,
        after=second.model_version,
    )
    assert await model.diff(before=first.model_version, after=revised.candidate) == revised.changes
    assert await model.get_audit_history() == audit


async def test_publish_requires_the_exact_preparation_encoding(
    database_backend: DatabaseBackend,
) -> None:
    config = database_backend.config
    project = await Client(actor="author", config=config).create_project(name="recruitment")
    model = await project.create_model(
        name="roles", kind=ModelKind.OBSERVED, description="Recruitment roles."
    )
    await _review_concept(model=model, name="applicant")
    prepared = await model.prepare_publication()
    shifted = replace(
        prepared, prepared_at=prepared.prepared_at.astimezone(timezone(timedelta(hours=2)))
    )
    assert shifted == prepared
    assert shifted.prepared_at.isoformat() != prepared.prepared_at.isoformat()
    before = await model.get_audit_history()

    async def publish(target: Model, snapshot: PreparedPublication) -> DomainModelBundle:
        return await target.publish(
            publication=snapshot,
            version="1",
            reason="Release.",
            idempotency_key="first",
        )

    with pytest.raises(StaleStateError):
        _ = await publish(model, shifted)

    reopened_project = await Client(actor="author", config=config).get_project(name=project.name)
    reopened = await reopened_project.get_model(name=model.info.name)
    assert (await reopened.list_versions()).items == ()
    assert await reopened.get_audit_history() == before
    release = await publish(reopened, prepared)
    assert await publish(model, prepared) == release


async def test_concurrent_publication_claims_one_version(database_backend: DatabaseBackend) -> None:
    project = await Client(actor="author", config=database_backend.config).create_project(
        name="recruitment",
    )
    model = await project.create_model(
        kind=ModelKind.OBSERVED,
        name="observed",
        description="Recruitment.",
    )
    foreign = await project.create_model(
        kind=ModelKind.OBSERVED,
        name="foreign",
        description="Separate model.",
    )
    await _review_concept(model=model, name="actor")
    prepared = await model.prepare_publication()
    with pytest.raises(ScopeMismatchError):
        _ = await foreign.publish(
            publication=prepared,
            version="1",
            reason="Wrong scope.",
        )

    async def release(*, actor: str) -> bool:
        handle = await (
            await Client(actor=actor, config=database_backend.config).get_project(name=project.name)
        ).get_model(name=model.info.name)
        try:
            _ = await handle.publish(publication=prepared, version="1", reason="Release.")
        except VersionExistsError:
            return False
        return True

    outcomes = await asyncio.gather(release(actor="owner"), release(actor="delegate"))
    assert sorted(outcomes) == [False, True]
    assert len((await model.list_versions()).items) == 1


async def test_publishing_rechecks_policy_and_rolls_back_failed_audit(
    database_backend: DatabaseBackend,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = database_backend.config
    project = await Client(actor="author", config=config).create_project(name="recruitment")
    model = await project.create_model(
        kind=ModelKind.OBSERVED,
        name="observed",
        description="Recruitment.",
    )
    await _review_concept(model=model, name="actor")
    prepared = await model.prepare_publication()
    policy_project = await Client(
        actor="owner",
        config=config.model_copy(
            update={"publication": PublicationPolicy(allow_reviewed_nonblocking_questions=False)}
        ),
    ).get_project(name=project.name)
    policy_model = await policy_project.get_model(name=model.info.name)
    with pytest.raises(StaleStateError):
        _ = await policy_model.publish(
            publication=prepared,
            version="1",
            reason="Release.",
        )
    with pytest.raises(StaleStateError):
        _ = await model.publish(
            publication=replace(prepared, policy_fingerprint="forged"),
            version="1",
            reason="Release.",
        )

    async def fail_append(
        _self: sqlalchemy_audit_repository.SqlAlchemyAuditRepository, *, record: AuditRecord
    ) -> None:
        assert record.action is AuditAction.PUBLISH
        raise RuntimeError("Simulated write failure")

    insert = SQLitePublications.add_bundle
    complete = idempotency.SqlAlchemyIdempotencyRepository.complete

    async def fail_insert(repo: SQLitePublications, *, bundle: DomainModelBundle) -> None:
        await insert(repo, bundle=bundle)
        raise RuntimeError("Simulated write failure")

    async def fail_complete(
        repo: idempotency.SqlAlchemyIdempotencyRepository,
        *,
        invocation: Invocation,
        lease: Lease,
        outcome: OperationOutcome,
    ) -> None:
        await complete(repo, invocation=invocation, lease=lease, outcome=outcome)
        raise RuntimeError("Simulated write failure")

    audit = await model.get_audit_history()
    for target, name, failure in (
        (SQLitePublications, "add_bundle", fail_insert),
        (sqlalchemy_audit_repository.SqlAlchemyAuditRepository, "append", fail_append),
        (idempotency.SqlAlchemyIdempotencyRepository, "complete", fail_complete),
    ):
        with monkeypatch.context() as patch:
            patch.setattr(target, name, failure)
            with pytest.raises(RuntimeError, match="Simulated write failure"):
                _ = await model.publish(
                    publication=prepared, version="1", reason="Release.", idempotency_key="release"
                )
        reader = await (
            await Client(actor="reader", config=config).get_project(name=project.name)
        ).get_model(name=model.info.name)
        assert await reader.get_audit_history() == audit
        assert (await reader.list_versions()).items == ()
    bundle = await model.publish(
        publication=prepared,
        version="1",
        reason="Release.",
        idempotency_key="release",
    )
    assert bundle.approval.publication_id == prepared.id


async def test_publish_retry_recovers_a_committed_release_after_lost_acknowledgment(
    database_backend: DatabaseBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = database_backend.config
    project = await Client(actor="publisher", config=config).create_project(name="recruitment")
    model = await project.create_model(
        kind=ModelKind.OBSERVED,
        name="observed",
        description="Recruitment.",
    )
    await _review_concept(model=model, name="actor")
    prepared = await model.prepare_publication()
    commit = AsyncSession.commit

    async def lose_acknowledgment(session: AsyncSession) -> None:
        await commit(session)
        raise TimeoutError("Publish commit acknowledgment lost")

    with monkeypatch.context() as fault:
        fault.setattr(AsyncSession, "commit", lose_acknowledgment)
        with pytest.raises(TimeoutError, match="acknowledgment lost"):
            _ = await model.publish(
                publication=prepared,
                version="release-1",
                reason="Release the inspected preparation.",
                idempotency_key="publish-once",
            )

    reloaded_project = await Client(actor="publisher", config=config).get_project(
        name="recruitment"
    )
    reloaded = await reloaded_project.get_model(name="observed")
    before = await reloaded.get_version(version="release-1")
    audit = await reloaded.get_audit_history()
    (event,) = (item for item in audit.items if item.action is AuditAction.PUBLISH)
    assert event.actor == "publisher"
    expected = {before.id, before.approval.id}
    recorded = {item.resource_id for item in event.after if isinstance(item, AuditResource)}
    assert len(event.after) == len(expected)
    assert recorded == expected
    assert before.approval.publication_id == prepared.id
    replay = await reloaded.publish(
        publication=prepared,
        version="release-1",
        reason="Release the inspected preparation.",
        idempotency_key="publish-once",
    )
    assert replay == before
    assert [item.version for item in (await reloaded.list_versions()).items] == ["release-1"]
    assert await reloaded.get_audit_history() == audit


async def test_publication_requires_the_last_inspected_release(
    database_backend: DatabaseBackend,
) -> None:
    config = database_backend.config
    project = await Client(actor="Alice", config=config).create_project(name="delivery")
    alice = await project.create_model(
        name="charges", kind=ModelKind.OBSERVED, description="Delivery."
    )
    await _review_concept(model=alice, name="estimate")
    first = await alice.publish(
        publication=await alice.prepare_publication(),
        version="41",
        reason="Initial release.",
    )
    other = await Client(actor="Bob", config=config).get_project(name="delivery")
    bob = await other.get_model(name="charges")
    inspected = await alice.prepare_publication()
    competing = await bob.prepare_publication()
    assert inspected.changes.before == competing.changes.before == first.model_version
    assert inspected.candidate.content_hash == competing.candidate.content_hash
    winner = await bob.publish(
        publication=competing, version="43", reason="Publish.", idempotency_key="bob"
    )
    with pytest.raises(StaleStateError):
        _ = await alice.publish(
            publication=inspected,
            version="42",
            reason="Publish.",
            idempotency_key="alice",
        )
    fresh = await (
        await Client(actor="Alice", config=config).get_project(name="delivery")
    ).get_model(name="charges")
    assert [item.version for item in (await fresh.list_versions()).items] == ["41", "43"]
    assert await fresh.get_publication(publication_id=inspected.id) == inspected
    assert [
        a.after[0].resource_id
        for a in (await fresh.get_audit_history()).items
        if a.action == AuditAction.PUBLISH and isinstance(a.after[0], AuditResource)
    ] == [first.id, winner.id]
    new = await fresh.prepare_publication()
    assert new.changes.before == winner.model_version
    last = await fresh.publish(
        publication=new, version="42", reason="Publish.", idempotency_key="fresh"
    )
    replay = await bob.publish(
        publication=competing, version="43", reason="Publish.", idempotency_key="bob"
    )
    assert replay.serialize() == winner.serialize()
    assert [item.version for item in (await fresh.list_versions()).items] == ["41", "43", "42"]
    assert [
        a.after[0].resource_id
        for a in (await fresh.get_audit_history()).items
        if a.action == AuditAction.PUBLISH and isinstance(a.after[0], AuditResource)
    ] == [first.id, winner.id, last.id]


@pytest.mark.parametrize("base", ["initial", "published", "derived"])
async def test_two_distinct_labels_require_fresh_inspection(
    database_backend: DatabaseBackend,
    base: str,
) -> None:
    config = database_backend.config
    project = await Client(actor="owner", config=config).create_project(name="delivery")
    model = await project.create_model(
        kind=ModelKind.OBSERVED, name="delivery", description="Freight."
    )
    await _review_concept(model=model, name="charge")
    if base != "initial":
        source = await model.publish(
            publication=await model.prepare_publication(), version="previous", reason="Start."
        )
        if base == "derived":
            model = await project.create_model(
                kind=ModelKind.PROPOSED,
                name="proposed",
                description="Revised freight.",
                copy_from=source,
            )
            concept = await model.get_concept(name="charge")
            case = await model.propose_definition_revision(
                definition_id=concept.id,
                expected_revision=concept.revision,
                display_name=concept.display_name,
                body=concept.body,
                meaning="Net charge.",
                reason="Review the local charge.",
                support=ProposedSupport(
                    origin=AuthoredOrigin(
                        actor="owner",
                        at=datetime.now(UTC),
                        intent=True,
                        reason="Set the local amount.",
                    )
                ),
            )
            _ = await model.record_decision(case=case, decision=AcceptChanges(reason="Accept."))
    other = await (
        await Client(actor="second", config=config).get_project(name=project.name)
    ).get_model(name=model.info.name)
    first, second = await model.prepare_publication(), await other.prepare_publication()
    assert first.comparison_base == second.comparison_base
    before = (await other.list_versions()).items
    # SQLite serializes at transaction entry, so both clients must rendezvous outside it.
    ready = asyncio.Barrier(2)

    async def commit(
        handle: Model, inspected: PreparedPublication, label: str
    ) -> DomainModelBundle | None:
        _ = await ready.wait()
        try:
            return await handle.publish(
                publication=inspected, version=label, reason="Publish.", idempotency_key=label
            )
        except StaleStateError:
            return None

    async with asyncio.timeout(90):
        results = await asyncio.gather(commit(model, first, "one"), commit(other, second, "two"))
    (winner,) = (bundle for bundle in results if bundle is not None)
    assert (await other.list_versions()).items == (*before, winner.model_version)
    assert (await model.get_version(version=winner.version)).serialize() == winner.serialize()
    assert (
        len(
            [
                row
                for row in (await other.get_audit_history()).items
                if row.action is AuditAction.PUBLISH
            ]
        )
        == len(before) + 1
    )
