"""Exercise an explicitly initialized PostgreSQL workspace through the public SDK."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

import pytest
from sqlalchemy import text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from domain_kernel import (
    AcceptChanges,
    Client,
    ClientConfiguration,
    ConceptDefinition,
    DomainModelBundle,
    MissingCapabilityError,
    ModelKind,
    ProjectId,
    ProjectInfo,
    ProjectNotFoundError,
    UnsupportedCapabilityError,
)
from domain_kernel._database import (
    DatabaseSchemaError,
    PostgreSQLSettings,
    PostgreSQLUnitOfWorkFactory,
    SchemaManager,
)
from domain_kernel.configuration import Env, PostgreSQL
from domain_kernel.review.infrastructure.decision_audit import DecisionAudit
from domain_kernel.shared.infrastructure.persistence.schema_row import SchemaRow
from domain_kernel.shared.infrastructure.postgresql_database import PostgreSQLDatabase

if TYPE_CHECKING:
    from pathlib import Path

    from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def test_explicit_postgres_schema_survives_workspace_restart(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dsn = os.environ.get("DK_TEST_POSTGRES_DSN")
    if dsn is None:
        pytest.skip("Provide a disposable PostgreSQL DSN for the integration test")
    schema = f"dk_test_{uuid4().hex}"
    monkeypatch.setenv("DK_STATE_DSN", dsn)
    configuration = ClientConfiguration(
        base_dir=tmp_path,
        database=PostgreSQL(dsn=Env(env="DK_STATE_DSN"), schema_name=schema),
    )
    client = Client(config=configuration)
    with pytest.raises(UnsupportedCapabilityError, match="PostgreSQL"):
        _ = await client.inspect_database()
    with pytest.raises(UnsupportedCapabilityError, match="PostgreSQL"):
        await client.initialize_database()
    with pytest.raises(DatabaseSchemaError):
        _ = await client.create_project(actor="author", name="recruitment")
    await SchemaManager(settings=PostgreSQLSettings(dsn=dsn, schema=schema)).initialize()
    project = await client.create_project(actor="author", name="recruitment")
    model = await project.create_model(
        actor="author",
        name="formal",
        kind=ModelKind.PROPOSED,
        description="Review recruitment.",
    )
    proposal = await model.propose_definition(
        actor="author",
        name="recruitment-ai-system",
        meaning="A system intended for recruitment.",
        body=ConceptDefinition(),
        reason="Record the reviewed purpose.",
    )
    _ = await model.record_decision(
        actor="reviewer", case=proposal, decision=AcceptChanges(reason="Reviewed.")
    )
    prepared = await model.prepare_publication(actor="author", idempotency_key="prepare")
    release = await model.publish(
        actor="publisher",
        publication=prepared,
        version="1.0.0",
        reason="Deliver the reviewed definition.",
        idempotency_key="publish",
    )
    restarted_project = await Client(config=configuration).get_project(name="recruitment")
    restarted = await restarted_project.get_model(name="formal")
    restored = await restarted.get_version(version="1.0.0")
    assert restarted.scope == model.scope
    assert restored == DomainModelBundle.deserialize(payload=release.serialize())
    assert not (tmp_path / ".domain-kernel" / "state.sqlite3").exists()


async def test_concurrent_commit_does_not_invalidate_the_audit_snapshot(
    database_backend: DatabaseBackend,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Commit through a second client between the event and decision queries."""
    if not isinstance(database_backend.settings, PostgreSQLSettings):
        pytest.skip("SQLite holds a read lock until this transaction ends")
    config = database_backend.config
    project = await Client(config=config).create_project(actor="writer", name="freight")
    writer = await project.create_model(
        actor="writer", name="terms", kind=ModelKind.OBSERVED, description="Charges."
    )
    first, second = [
        await writer.propose_definition(
            actor="writer",
            name=name,
            meaning="A charge.",
            body=ConceptDefinition(),
            reason="Check the charge.",
        )
        for name in ("estimate", "actual")
    ]
    _ = await writer.record_decision(
        actor="reviewer", case=first, decision=AcceptChanges(reason="Checked the estimate.")
    )
    reader = await Client(config=config).get_project(name="freight")
    initial = await reader.get_audit_history()
    load = DecisionAudit.load
    committed = False

    async def interleave(
        *, session: AsyncSession, project: str | None, model: str | None
    ) -> DecisionAudit:
        nonlocal committed
        page = await load(session=session, project=project, model=model)
        if not committed:
            committed = True
            _ = await writer.record_decision(
                actor="reviewer",
                case=second,
                decision=AcceptChanges(reason="Checked the actual charge."),
            )
        return page

    with monkeypatch.context() as patch:
        patch.setattr(DecisionAudit, "load", staticmethod(interleave))
        assert await reader.get_audit_history() == initial
    assert committed
    latest = await reader.get_audit_history()
    assert latest.items[:-1] == initial.items
    assert latest.items[-1].reason == "Checked the actual charge."


async def test_sessions_are_isolated_and_nested_transactions_are_rejected(
    database_backend: DatabaseBackend,
) -> None:
    project = ProjectInfo(
        id=ProjectId(value="isolation"),
        name="isolation",
        display_name="Isolated project",
        created_at=datetime.now(tz=UTC),
    )
    factory = database_backend.factory()
    async with factory() as writer, factory() as reader:
        async with writer.begin():
            await writer.projects.create(project=project)
            with pytest.raises(RuntimeError, match="already active"):
                async with writer.begin():
                    pytest.fail("Nested transaction unexpectedly started")
            async with reader.begin(read_only=True):
                with pytest.raises(ProjectNotFoundError):
                    _ = await reader.projects.get(name=project.name)
        async with reader.begin(read_only=True):
            materialized = await reader.projects.get(name=project.name)
    assert materialized == project


@pytest.mark.parametrize("version", ["14", "15", "16"])
async def test_postgres_rejects_workspaces_without_required_evidence_commitments(
    database_backend: DatabaseBackend,
    version: str,
) -> None:
    settings = database_backend.settings
    if not isinstance(settings, PostgreSQLSettings):
        pytest.skip("Test the PostgreSQL workspace version")
    engine = PostgreSQLDatabase.create_engine(settings=settings)
    try:
        scoped = PostgreSQLDatabase.scope_engine(engine=engine, settings=settings)
        async with scoped.begin() as connection:
            _ = await connection.execute(update(SchemaRow).values(version=version))
        with pytest.raises(DatabaseSchemaError):
            _ = await Client(config=database_backend.config).list_projects()
        with pytest.raises(DatabaseSchemaError):
            await SchemaManager(settings=settings).initialize()
    finally:
        await engine.dispose()


async def test_postgres_borrowed_pool_remains_open_after_setup_and_operations(
    database_backend: DatabaseBackend,
) -> None:
    settings = database_backend.settings
    if not isinstance(settings, PostgreSQLSettings):
        pytest.skip("Test the PostgreSQL pool binding")
    engine = create_async_engine(
        make_url(settings.dsn).set(drivername="postgresql+psycopg"),
        pool_size=1,
        max_overflow=0,
        hide_parameters=True,
    )
    original_pool = engine.pool
    try:
        await SchemaManager(settings=settings, engine=engine).initialize()
        factory = PostgreSQLUnitOfWorkFactory(settings=settings, engine=engine)
        async with factory() as transaction, transaction.begin():
            _ = await transaction.projects.list(limit=1, cursor=None)
        assert engine.pool is original_pool
        async with engine.connect() as connection:
            assert (await connection.scalar(text("SELECT 1"))) == 1
    finally:
        await engine.dispose()


async def test_postgres_missing_driver_never_redirects_to_sqlite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable(*_args: object, **_options: object) -> AsyncEngine:
        raise ModuleNotFoundError("psycopg")

    monkeypatch.setattr(
        "domain_kernel.shared.infrastructure.postgresql_database.create_async_engine", unavailable
    )
    monkeypatch.setenv("DK_TEST_STATE_DSN", "postgresql://user@127.0.0.1/test")
    client = Client(
        config=ClientConfiguration(
            base_dir=tmp_path,
            database=PostgreSQL(dsn=Env(env="DK_TEST_STATE_DSN")),
        )
    )
    with pytest.raises(MissingCapabilityError, match="postgres extra"):
        _ = await client.list_projects()
    assert not (tmp_path / ".domain-kernel").exists()
