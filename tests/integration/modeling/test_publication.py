"""Verify reviewed releases across independent workspace handles."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import timedelta, timezone
from typing import TYPE_CHECKING

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from domain_kernel import (
    AcceptChanges,
    AuditAction,
    AuditResource,
    Client,
    ConceptDefinition,
    IdempotencyConflictError,
    ModelKind,
    PublicationBlockedError,
    StaleStateError,
)
from domain_kernel.configuration import PublicationPolicy
from domain_kernel.publication.domain.errors.version_exists_error import VersionExistsError
from domain_kernel.shared.errors.scope_mismatch_error import ScopeMismatchError
from domain_kernel.shared.infrastructure.persistence.repositories import sqlalchemy_audit_repository

if TYPE_CHECKING:
    from domain_kernel import DomainModelBundle, Publication
    from domain_kernel.modeling.api.model import Model
    from domain_kernel.shared.domain.entities.audit_record import AuditRecord
    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def _review_concept(*, model: Model, name: str) -> None:
    case = await model.propose_definition(
        actor="author",
        name=name,
        meaning="A role in recruitment.",
        body=ConceptDefinition(),
        reason="Add a recruitment role.",
    )
    _ = await model.record_decision(
        actor="reviewer",
        case=case,
        decision=AcceptChanges(reason="Role agreed."),
    )


async def test_preparation_and_exact_releases_replay_across_clients(
    database_backend: DatabaseBackend,
) -> None:
    config = database_backend.config
    project = await Client(config=config).create_project(actor="author", name="recruitment")
    model = await project.create_model(
        actor="author",
        name="observed",
        kind=ModelKind.OBSERVED,
        description="Recruitment.",
    )
    case = await model.propose_definition(
        actor="author",
        name="provider",
        meaning="The provider.",
        body=ConceptDefinition(),
        reason="Review the provider role.",
    )
    with pytest.raises(PublicationBlockedError) as caught:
        _ = await model.prepare_publication(actor="editor", idempotency_key="blocked")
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
            actor="owner",
            reason="Release.",
        )

    _ = await model.record_decision(
        actor="reviewer",
        case=case,
        decision=AcceptChanges(reason="Provider agreed."),
    )
    reopened_project = await Client(config=config).get_project(name=project.name)
    reopened = await reopened_project.get_model(name=model.info.name)
    with pytest.raises(PublicationBlockedError) as replay:
        _ = await reopened.prepare_publication(actor="editor", idempotency_key="blocked")
    assert replay.value.publication == blocked
    prepared = await reopened.prepare_publication(actor="editor", idempotency_key="ready")
    assert prepared.ready
    assert (await model.list_versions()).items == ()
    inspected = await model.get_publication(publication_id=prepared.id)
    first = await model.publish(
        publication=inspected,
        version="1.0.0",
        actor="owner",
        reason="Release.",
        idempotency_key="first",
    )
    assert first.approval.actor == "owner"
    assert first.approval.reason == "Release."
    assert first.approval.candidate_hash == prepared.candidate.content_hash
    assert first.publication == inspected

    await _review_concept(model=reopened, name="deployer")
    assert await model.prepare_publication(actor="editor", idempotency_key="ready") == prepared
    assert (
        await reopened.publish(
            publication=prepared,
            version="1.0.0",
            actor="owner",
            reason="Release.",
            idempotency_key="first",
        )
        == first
    )
    with pytest.raises(IdempotencyConflictError):
        _ = await reopened.publish(
            publication=prepared,
            version="1.0.0",
            actor="other",
            reason="Release.",
            idempotency_key="first",
        )
    with pytest.raises(StaleStateError):
        _ = await reopened.publish(
            publication=prepared,
            version="1.1.0",
            actor="owner",
            reason="Release.",
        )
    revised = await reopened.prepare_publication(actor="editor")
    with pytest.raises(VersionExistsError):
        _ = await reopened.publish(
            publication=revised,
            version="1.0.0",
            actor="owner",
            reason="Duplicate.",
        )
    second = await reopened.publish(
        publication=revised,
        version="1.1.0",
        actor="owner",
        reason="Release the deployer.",
    )
    assert await reopened.get_version(version="1.0.0") == first
    page = await model.list_versions(limit=1)
    assert page.items == (first,)
    assert page.next_cursor is not None
    assert (await model.list_versions(limit=1, cursor=page.next_cursor)).items == (second,)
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
    project = await Client(config=config).create_project(actor="author", name="recruitment")
    model = await project.create_model(
        actor="author", name="roles", kind=ModelKind.OBSERVED, description="Recruitment roles."
    )
    await _review_concept(model=model, name="applicant")
    prepared = await model.prepare_publication(actor="editor")
    shifted = replace(
        prepared, prepared_at=prepared.prepared_at.astimezone(timezone(timedelta(hours=2)))
    )
    assert shifted == prepared
    assert shifted.prepared_at.isoformat() != prepared.prepared_at.isoformat()
    before = await model.get_audit_history()

    async def publish(target: Model, snapshot: Publication) -> DomainModelBundle:
        return await target.publish(
            publication=snapshot,
            version="1",
            actor="owner",
            reason="Release.",
            idempotency_key="first",
        )

    with pytest.raises(StaleStateError):
        _ = await publish(model, shifted)

    reopened_project = await Client(config=config).get_project(name=project.name)
    reopened = await reopened_project.get_model(name=model.info.name)
    assert (await reopened.list_versions()).items == ()
    assert await reopened.get_audit_history() == before
    release = await publish(reopened, prepared)
    assert await publish(model, prepared) == release


async def test_concurrent_publication_claims_one_version(database_backend: DatabaseBackend) -> None:
    project = await Client(config=database_backend.config).create_project(
        actor="author",
        name="recruitment",
    )
    model = await project.create_model(
        actor="author",
        kind=ModelKind.OBSERVED,
        name="observed",
        description="Recruitment.",
    )
    foreign = await project.create_model(
        actor="author",
        kind=ModelKind.OBSERVED,
        name="foreign",
        description="Separate model.",
    )
    await _review_concept(model=model, name="actor")
    prepared = await model.prepare_publication(actor="editor")
    with pytest.raises(ScopeMismatchError):
        _ = await foreign.publish(
            publication=prepared,
            version="1",
            actor="owner",
            reason="Wrong scope.",
        )

    async def release(*, actor: str) -> bool:
        try:
            _ = await model.publish(
                publication=prepared, version="1", actor=actor, reason="Release."
            )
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
    project = await Client(config=config).create_project(actor="author", name="recruitment")
    model = await project.create_model(
        actor="author",
        kind=ModelKind.OBSERVED,
        name="observed",
        description="Recruitment.",
    )
    await _review_concept(model=model, name="actor")
    prepared = await model.prepare_publication(actor="editor")
    policy_project = await Client(
        config=config.model_copy(
            update={"publication": PublicationPolicy(allow_reviewed_nonblocking_questions=False)}
        )
    ).get_project(name=project.name)
    policy_model = await policy_project.get_model(name=model.info.name)
    with pytest.raises(StaleStateError):
        _ = await policy_model.publish(
            publication=prepared,
            version="1",
            actor="owner",
            reason="Release.",
        )
    with pytest.raises(StaleStateError):
        _ = await model.publish(
            publication=replace(prepared, policy_fingerprint="forged"),
            version="1",
            actor="owner",
            reason="Release.",
        )

    async def fail_append(
        _self: sqlalchemy_audit_repository.SqlAlchemyAuditRepository, *, record: AuditRecord
    ) -> None:
        assert record.action is AuditAction.PUBLISH
        raise RuntimeError("Simulated write failure")

    audit = await model.get_audit_history()
    with monkeypatch.context() as patch:
        patch.setattr(sqlalchemy_audit_repository.SqlAlchemyAuditRepository, "append", fail_append)
        with pytest.raises(RuntimeError, match="Simulated write failure"):
            _ = await model.publish(
                publication=prepared,
                version="1",
                actor="owner",
                reason="Release.",
                idempotency_key="release",
            )
    assert await model.get_audit_history() == audit
    assert (await model.list_versions()).items == ()
    bundle = await model.publish(
        publication=prepared,
        version="1",
        actor="owner",
        reason="Release.",
        idempotency_key="release",
    )
    assert bundle.approval.publication_id == prepared.id


async def test_publish_retry_recovers_a_committed_release_after_lost_acknowledgment(
    database_backend: DatabaseBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = database_backend.config
    project = await Client(config=config).create_project(actor="author", name="recruitment")
    model = await project.create_model(
        actor="author",
        kind=ModelKind.OBSERVED,
        name="observed",
        description="Recruitment.",
    )
    await _review_concept(model=model, name="actor")
    prepared = await model.prepare_publication(actor="editor")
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
                actor="publisher",
                reason="Release the inspected preparation.",
                idempotency_key="publish-once",
            )

    reloaded_project = await Client(config=config).get_project(name="recruitment")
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
        actor="publisher",
        reason="Release the inspected preparation.",
        idempotency_key="publish-once",
    )
    assert replay == before
    assert [item.version for item in (await reloaded.list_versions()).items] == ["release-1"]
    assert await reloaded.get_audit_history() == audit
