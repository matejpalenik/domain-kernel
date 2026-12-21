"""Verify the audit, workspace revision and outcome boundary on a real file."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy.exc import IntegrityError

import domain_kernel as dk
from domain_kernel import ContentHash, ModelId, ModelScope, ProjectId, StaleStateError
from domain_kernel._database import SchemaManager, SQLiteSettings, SQLiteUnitOfWorkFactory
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.application.idempotency.lease import Lease
from domain_kernel.shared.application.idempotency.operation_outcome import OperationOutcome
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.entities.artifact import Artifact
from domain_kernel.shared.domain.entities.audit_record import AuditRecord
from domain_kernel.shared.domain.enums.audit_action import AuditAction
from domain_kernel.shared.domain.enums.audit_outcome import AuditOutcome
from domain_kernel.shared.domain.value_objects.audit_resource import AuditResource
from domain_kernel.shared.identifiers.audit_id import AuditId

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]
_SCOPE = ModelScope(project_id=ProjectId(value="recruitment"), model_id=ModelId(value="observed"))
_HASH = ContentHash(value=f"sha256:{'a' * 64}")


@pytest_asyncio.fixture
async def database(tmp_path: Path) -> SQLiteUnitOfWorkFactory:
    settings = SQLiteSettings(path=tmp_path / "state.sqlite3")
    await SchemaManager(settings=settings).initialize()
    with closing(sqlite3.connect(database=settings.path)) as connection, connection:
        _ = connection.execute(
            "INSERT INTO dk_project VALUES (?, ?, ?, ?)",
            ("recruitment", "recruitment", "Recruitment", "2026-11-16T00:00:00+00:00"),
        )
        _ = connection.execute(
            "INSERT INTO dk_model VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "recruitment",
                "observed",
                "observed",
                "Observed",
                "Scope",
                "observed",
                "2026-11-16T00:00:00+00:00",
                0,
            ),
        )
    return SQLiteUnitOfWorkFactory(settings=settings)


def _event(*, identity: str) -> AuditRecord:
    return AuditRecord(
        id=AuditId(value=identity),
        project_id=_SCOPE.project_id,
        model_id=_SCOPE.model_id,
        actor="editor",
        recorded_at=datetime(2026, 11, 16, tzinfo=UTC),
        action=AuditAction.DECIDE_REVIEW,
        outcome=AuditOutcome.SUCCEEDED,
        before=[AuditResource(resource_id=_SCOPE.model_id, revision=0, content_hash=_HASH)],
        after=[AuditResource(resource_id=_SCOPE.model_id, revision=1, content_hash=_HASH)],
        reason="The inspected shape retains its unit reference.",
    )


async def _reject_definition(*, path: Path) -> tuple[AuditRecord, AuditRecord]:
    """Create an owned decision and its request without advancing the workspace revision."""
    config = dk.ClientConfiguration(base_dir=path.parent, database=dk.SQLite(path=path))
    project = await dk.Client(actor="writer", config=config).get_project(name="recruitment")
    model = await project.get_model(name="observed")
    case = await model.propose_definition(
        name="charge",
        meaning="An estimated charge.",
        body=dk.ConceptDefinition(),
        reason="Check the unit.",
    )
    decision = dk.RejectChanges(reason="Missing unit.")
    editor = await dk.Client(actor="editor", config=config).get_project(name=project.name)
    reviewer = await editor.get_model(name=model.info.name)
    receipt = await reviewer.record_decision(case=case, decision=decision)
    assert receipt.workspace_revision == 0
    proposal, recorded = (await model.get_audit_history()).items[-2:]
    assert proposal.action is AuditAction.PROPOSE_CHANGE
    assert proposal.actor == "writer"
    assert recorded.action is AuditAction.DECIDE_REVIEW
    assert recorded.outcome is AuditOutcome.SUCCEEDED
    assert recorded.actor == "editor"
    assert recorded.reason == decision.reason
    resolved, effect = recorded.after
    assert isinstance(resolved, AuditResource)
    assert resolved.resource_id == case.id
    assert isinstance(effect, AuditResource)
    assert effect.resource_id == receipt.decision_id
    return proposal, recorded


async def test_successful_review_audit_requires_a_decision(
    database: SQLiteUnitOfWorkFactory, tmp_path: Path
) -> None:
    path = tmp_path / "state.sqlite3"
    _ = await _reject_definition(path=path)
    assert (await database.inspect()).code == "database_ready"
    async with database() as transaction, transaction.begin():
        await transaction.audit.append(record=_event(identity="recorded"))

    before = path.read_bytes()
    report = await database.inspect()
    assert report.code == "database_record"
    assert report.record_family == "decision"
    assert report.record_id
    async with database() as transaction, transaction.begin(read_only=True):
        with pytest.raises(dk.DatabaseCompatibilityError) as read:
            _ = await transaction.audit.list(
                project_id=_SCOPE.project_id, model_id=_SCOPE.model_id, limit=10, cursor=None
            )
        assert read.value.code == report.code
        assert read.value.record_family == report.record_family
        assert read.value.record_id == report.record_id
    with pytest.raises(dk.DatabaseCompatibilityError) as write:
        async with database() as transaction, transaction.begin():
            pytest.fail("A successful review event without a decision allowed a write")
    assert write.value.inspection == report
    assert path.read_bytes() == before


async def test_failed_audit_rolls_back_revision_and_replay_outcome(
    database: SQLiteUnitOfWorkFactory, tmp_path: Path
) -> None:
    proposal, original = await _reject_definition(path=tmp_path / "state.sqlite3")
    invocation = Invocation.resolve(
        project_id=_SCOPE.project_id,
        model_id=_SCOPE.model_id,
        operation="decide_review",
        actor="editor",
        key="case-1",
        intent={"version": 1},
    )

    async def produce_duplicate_event() -> None:
        async with database() as transaction, transaction.begin():
            lease = await transaction.operations.claim(invocation=invocation, owner="reviewer")
            assert isinstance(lease, Lease)
            await transaction.revisions.advance(scope=_SCOPE, expected_revision=0)
            await transaction.operations.complete(
                invocation=invocation,
                lease=lease,
                outcome=OperationOutcome(resource_kind="decision", resource_id="rolled-back"),
            )
            await transaction.audit.append(record=original)

    with pytest.raises(IntegrityError):
        await produce_duplicate_event()

    async with database() as transaction, transaction.begin():
        assert await transaction.revisions.revision(scope=_SCOPE) == 0
        page = await transaction.audit.list(
            project_id=_SCOPE.project_id,
            model_id=_SCOPE.model_id,
            limit=10,
            cursor=None,
        )
        assert isinstance(
            await transaction.operations.claim(invocation=invocation, owner="retry"), Lease
        )
        await transaction.revisions.advance(scope=_SCOPE, expected_revision=0)
        with pytest.raises(StaleStateError):
            await transaction.revisions.advance(scope=_SCOPE, expected_revision=0)
    assert page.items == (proposal, original)


async def test_audit_pages_preserve_history_and_bind_scope(
    database: SQLiteUnitOfWorkFactory, tmp_path: Path
) -> None:
    artifact = Artifact(
        project_id=_SCOPE.project_id,
        model_id=_SCOPE.model_id,
        key="recruitment.json",
        store="exports",
        content_hash=_HASH,
    )
    intent = replace(
        _event(identity="intent"),
        action=AuditAction.EXPORT,
        outcome=AuditOutcome.STARTED,
        before=[],
        after=[],
        requested_artifact=artifact,
    )
    verified = replace(
        intent,
        id=AuditId(value="complete"),
        parent_id=intent.id,
        outcome=AuditOutcome.SUCCEEDED,
        requested_artifact=None,
        after=[artifact],
    )
    async with database() as transaction, transaction.begin():
        await transaction.audit.append(record=intent)
        await transaction.audit.append(record=verified)

    async with database() as transaction, transaction.begin():
        first = await transaction.audit.list(
            project_id=_SCOPE.project_id,
            model_id=_SCOPE.model_id,
            limit=1,
            cursor=None,
        )
    assert first.items == (intent,)
    assert first.next_cursor is not None

    _ = await _reject_definition(path=tmp_path / "state.sqlite3")

    async with database() as transaction, transaction.begin():
        with pytest.raises(ValueError, match="same audit history query"):
            _ = await transaction.audit.list(
                project_id=_SCOPE.project_id,
                model_id=None,
                limit=1,
                cursor=first.next_cursor,
            )
        second = await transaction.audit.list(
            project_id=_SCOPE.project_id,
            model_id=_SCOPE.model_id,
            limit=1,
            cursor=first.next_cursor,
        )
    assert second.items == (verified,)
    assert second.next_cursor is None


async def test_unassessed_projection_receipts_survive_reopen_and_unrelated_writes(
    database: SQLiteUnitOfWorkFactory, tmp_path: Path
) -> None:
    # Fixed WS-1 bytes from the original projection writer, including all four duty kinds.
    fixtures = Path(__file__).parent / "fixtures"
    receipts = [
        (fixtures / f"ws1-{kind}.json").read_bytes().removesuffix(b"\n")
        for kind in ("schema", "graph")
    ]
    path = tmp_path / "state.sqlite3"
    async with database() as transaction, transaction.begin():
        for kind in ("schema", "graph"):
            effect = Artifact(
                project_id=_SCOPE.project_id,
                model_id=_SCOPE.model_id,
                key=f"projects/recruitment/{kind}",
                store="artifacts",
                content_hash=_HASH,
            )
            await transaction.audit.append(
                record=replace(
                    _event(identity=kind), action=AuditAction.EXPORT, before=[], after=[effect]
                )
            )
    with closing(sqlite3.connect(database=path)) as connection, connection:
        for kind, receipt in zip(("schema", "graph"), receipts, strict=True):
            _ = connection.execute(
                """UPDATE dk_audit_effect SET identity = ?
                   WHERE event = (SELECT number FROM dk_audit WHERE id = ?)
                   AND kind = 'artifact-record'""",
                (receipt.decode(), kind),
            )

    client = dk.Client(
        actor="reader",
        config=dk.ClientConfiguration(base_dir=tmp_path, database=dk.SQLite(path=path)),
    )
    assert (await client.inspect_database()).status == "ready"
    _ = await client.create_project(name="unrelated")
    project = await client.get_project(name="recruitment")
    history = await project.get_audit_history()
    schema, graph = (event.after[0] for event in history.items)
    assert isinstance(schema, Artifact)
    assert isinstance(graph, Artifact)
    assert schema.schema is not None
    assert graph.semantic is not None
    assert schema.schema.assessment_hash is None
    assert graph.semantic.role is dk.RdfGraphRole.ONTOLOGY
    assert graph.semantic.assessment_hash is None
    assert graph.semantic.manifest is None
    assert [RecordCodec.encode(value=item) for item in (schema, graph)] == receipts
    # A modern graph receipt stripped of its assessment and manifest cannot pass as historical.
    hybrid = receipts[1].replace(b'"SemanticGraphRole"', b'"RdfGraphRole"')
    with pytest.raises(ValueError, match="canonical"):
        _ = RecordCodec.decode(content=hybrid, expected=Artifact)


async def test_workspace_scope_foreign_keys_apply_on_every_connection(
    database: SQLiteUnitOfWorkFactory,
) -> None:
    missing_model = replace(
        _event(identity="bad-scope"),
        model_id=ModelId(value="missing"),
        before=[],
        after=[],
    )

    async def append_outside_scope() -> None:
        async with database() as transaction, transaction.begin():
            await transaction.audit.append(record=missing_model)

    for _attempt in range(2):
        with pytest.raises(IntegrityError):
            await append_outside_scope()
