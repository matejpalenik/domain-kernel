"""Exercise the public client against disposable SQLite generations."""

from __future__ import annotations

import asyncio
import gc
import sqlite3
import traceback
from contextlib import closing
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk
from domain_kernel._database import SQLiteSettings, SQLiteUnitOfWorkFactory
from tests.support.discovery.create_discovery_workspace import create_discovery_workspace
from tests.support.discovery.v23_gateway import V23Gateway
from tests.support.modeling.attribution import AUTHOR

if TYPE_CHECKING:
    from pathlib import Path

_FAMILY_COUNT = 25
_ATTRIBUTION_VERSION = 3

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


def _snapshot(path: Path) -> dict[str, bytes]:
    return {entry.name: entry.read_bytes() for entry in path.parent.iterdir() if entry.is_file()}


async def test_explicit_database_is_inspected_initialized_and_reopened(tmp_path: Path) -> None:
    path = tmp_path / "host" / "named.sqlite3"
    config = dk.ClientConfiguration(base_dir=tmp_path, database=dk.SQLite(path=path))
    first, second = dk.Client(config=config), dk.Client(config=config)
    assert (await first.inspect_database()).status == "uninitialized"
    with pytest.raises(dk.DatabaseCompatibilityError) as error:
        _ = await first.list_projects()
    assert error.value.code == "database_uninitialized"
    assert not path.parent.exists()
    await first.initialize_database()
    project = await first.create_project(actor="writer", name="catalog")
    before = _snapshot(path)
    await second.initialize_database()
    assert (await second.get_project(name="catalog")).id == project.id
    report = await second.inspect_database()
    assert report.status == "ready"
    assert report.generation == "WS-1"
    assert report.schema_version == "15"
    assert ("discovery_run", 3) in report.record_versions
    assert ("source_ingestion", 2) in report.record_versions
    assert ("copy_intent", 2) in report.record_versions
    assert _snapshot(path) == before
    assert not (tmp_path / ".domain-kernel").exists()


async def test_two_default_clients_share_one_complete_generation(tmp_path: Path) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    clients = [dk.Client(config=config) for _ in range(2)]
    assert (await clients[0].inspect_database()).status == "uninitialized"
    assert not (tmp_path / ".domain-kernel").exists()
    _ = await asyncio.gather(*(client.list_projects() for client in clients))
    reports = await asyncio.gather(*(client.inspect_database() for client in clients))
    assert reports[0] == reports[1]
    assert reports[0].generation == "WS-1"
    assert reports[0].status == "ready"
    assert len(reports[0].record_versions) == _FAMILY_COUNT
    with closing(sqlite3.connect(database=tmp_path / ".domain-kernel/state.sqlite3")) as conn:
        assert conn.execute("PRAGMA application_id").fetchone() == (0x444B5753,)
        assert conn.execute("SELECT id, version FROM dk_schema").fetchall() == [(1, "15")]
        assert conn.execute(
            "SELECT family, version FROM dk_record_format WHERE generation='WS-1' ORDER BY family"
        ).fetchall() == list(reports[0].record_versions)
    project = await clients[0].create_project(actor="writer", name="shared")
    assert (await clients[1].get_project(name="shared")).id == project.id


@pytest.mark.parametrize("marker", ["application_id=12345678", "user_version=73"])
async def test_empty_foreign_database_is_preserved(tmp_path: Path, marker: str) -> None:
    path = tmp_path / ".domain-kernel/state.sqlite3"
    path.parent.mkdir()
    with closing(sqlite3.connect(database=path)) as conn:
        _ = conn.execute(f"PRAGMA {marker}")
    client = dk.Client(config=dk.ClientConfiguration(base_dir=tmp_path))
    before = _snapshot(path)
    assert (await client.inspect_database()).status == "incompatible"
    with pytest.raises(dk.DatabaseCompatibilityError):
        _ = await client.list_projects()
    with pytest.raises(dk.DatabaseCompatibilityError):
        await client.initialize_database()
    assert _snapshot(path) == before


@pytest.mark.parametrize("legacy", [True, False], ids=["alpha-14", "ws-1"])
async def test_obsolete_discovery_option_stops_reads_and_unrelated_writes(
    tmp_path: Path, *, legacy: bool
) -> None:
    model, source = await create_discovery_workspace(path=tmp_path, gateway=V23Gateway())
    run = await model.discover(actor="editor", sources=(source,))
    clients = [dk.Client(config=dk.ClientConfiguration(base_dir=tmp_path)) for _ in range(2)]
    models = [
        await (await client.get_project(name="recruitment")).get_model(name="locators")
        for client in clients
    ]
    assert await models[0].get_discovery_run(run_id=run.id) == run
    assert (await clients[0].inspect_database()).status == "ready"
    for index, client in enumerate(clients):
        _ = await client.create_project(actor="writer", name=f"warm-{index}")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        old = '"as_of":null,"competency_questions":[]'
        changed = old + ',"coverage_strategy":"focused"'
        assert (
            conn.execute(
                """UPDATE dk_discovery_run SET content=CAST(replace(content,?,?) AS BLOB)
                WHERE instr(content, ?) > 0""",
                (old, changed, old),
            ).rowcount
            == 1
        )
        if legacy:
            _ = conn.execute("DROP TABLE dk_record_format")
            _ = conn.execute("UPDATE dk_schema SET version='14'")
            _ = conn.execute("PRAGMA application_id=0")
    before = _snapshot(path)
    for client, current in zip(clients, models, strict=True):
        report = await client.inspect_database()
        assert report.status == "incompatible"
        assert report.record_family == "discovery_run"
        assert report.schema_version == ("14" if legacy else "15")
        assert report.record_id == run.id.value
        assert report.codec_version == 1
        assert report.record_version == (None if legacy else 3)
        if not legacy:
            # An unrelated read only needs metadata and its own rows.
            assert (await client.get_project(name="recruitment")).name == "recruitment"
        with pytest.raises(dk.DatabaseCompatibilityError) as refused:
            _ = await current.get_discovery_run(run_id=run.id)
        assert refused.value.inspection == report
        assert refused.value.record_family == "discovery_run"
        assert refused.value.record_id == run.id.value
        assert refused.value.recovery_guidance
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.list_discovery_runs()
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await client.create_project(actor="other", name="unrelated")
        with pytest.raises(dk.DatabaseCompatibilityError):
            await client.initialize_database()
        assert _snapshot(path) == before


@pytest.mark.parametrize(
    ("change", "schema", "family", "version"),
    [
        ("UPDATE dk_schema SET version='16'", "16", None, None),
        ("DELETE FROM dk_schema", None, None, None),
        ("PRAGMA application_id=0", None, None, None),
        ("DROP TABLE dk_discovery_run", "15", None, None),
        ("CREATE VIEW unrelated AS SELECT 1", "15", None, None),
        ("UPDATE dk_record_format SET version=8 WHERE family='decision'", "15", "decision", 8),
        (
            "UPDATE dk_record_format SET version=1 WHERE family='source_ingestion'",
            "15",
            "source_ingestion",
            1,
        ),
        (
            "UPDATE dk_record_format SET version=1 WHERE family='copy_intent'",
            "15",
            "copy_intent",
            1,
        ),
        (
            "UPDATE dk_record_format SET generation='WS-2' WHERE family='decision'",
            "15",
            "decision",
            3,
        ),
        ("UPDATE dk_record_format SET version=1 WHERE family='definition'", "15", "definition", 1),
        (
            "UPDATE dk_record_format SET version=1 WHERE family='review_case'",
            "15",
            "review_case",
            1,
        ),
        ("UPDATE dk_record_format SET version=1 WHERE family='decision'", "15", "decision", 1),
        ("UPDATE dk_record_format SET version=1 WHERE family='candidate'", "15", "candidate", 1),
        (
            "UPDATE dk_record_format SET version=1 WHERE family='candidate_review'",
            "15",
            "candidate_review",
            1,
        ),
        (
            "UPDATE dk_record_format SET version=1 WHERE family='publication'",
            "15",
            "publication",
            1,
        ),
        ("UPDATE dk_record_format SET version=1 WHERE family='bundle'", "15", "bundle", 1),
        (
            "UPDATE dk_record_format SET version=1 WHERE family='discovery_run'",
            "15",
            "discovery_run",
            1,
        ),
        (
            "UPDATE dk_record_format SET version=1 WHERE family='extraction_intent'",
            "15",
            "extraction_intent",
            1,
        ),
        (
            "UPDATE dk_record_format SET version=1 WHERE family='extraction_result'",
            "15",
            "extraction_result",
            1,
        ),
        ("DELETE FROM dk_record_format WHERE family='decision'", "15", "decision", None),
        ("INSERT INTO dk_record_format VALUES ('private-name','WS-1',1)", "15", None, None),
    ],
)
async def test_two_clients_refuse_existing_incompatible_generation(
    tmp_path: Path, change: str, schema: str | None, family: str | None, version: int | None
) -> None:
    path = tmp_path / "operator.sqlite3"
    config = dk.ClientConfiguration(base_dir=tmp_path, database=dk.SQLite(path=path))
    clients = (dk.Client(config=config), dk.Client(config=config))
    await clients[0].initialize_database()
    _ = await clients[0].create_project(actor="writer", name="original")
    assert (await clients[1].inspect_database()).status == "ready"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        _ = conn.execute(change)
    before = _snapshot(path)
    for client in clients:
        report = await client.inspect_database()
        assert report.status == "incompatible"
        assert report.schema_version == schema
        assert report.record_family == family
        assert report.record_version == version
        if "WS-2" in change:
            assert report.generation == "WS-2"
        assert "private-name" not in repr(report)
        with pytest.raises(dk.DatabaseCompatibilityError) as refused:
            _ = await client.list_projects()
        assert refused.value.inspection == report
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await client.create_project(actor="other", name="unrelated")
        with pytest.raises(dk.DatabaseCompatibilityError):
            await client.initialize_database()
        assert _snapshot(path) == before
    assert not (tmp_path / ".domain-kernel").exists()


@pytest.mark.parametrize("damage", ["field", "envelope", "text", "action", "blank_actor"])
async def test_decision_payload_requires_the_complete_supported_record(
    tmp_path: Path, damage: str
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    first, second = dk.Client(config=config), dk.Client(config=config)
    project = await first.create_project(actor="writer", name="original")
    model = await project.create_model(
        actor="writer", name="core", kind=dk.ModelKind.OBSERVED, description="Vocabulary."
    )
    case = await model.propose_definition(
        actor="writer",
        name="term",
        meaning="A term.",
        body=dk.ConceptDefinition(),
        reason="Initial proposal.",
    )
    receipt = await model.record_decision(
        actor="reviewer", case=case, decision=dk.AcceptChanges(reason="Approve.")
    )
    other = await (await second.get_project(name=project.name)).get_model(name=model.info.name)
    assert (await other.get_review_history(case_id=case.id)).items[0].id == receipt.decision_id
    assert (await first.inspect_database()).status == "ready"
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        if damage == "text":
            _ = conn.execute("UPDATE dk_decision SET content=CAST(content AS TEXT)")
        elif damage == "action":
            _ = conn.execute(
                """UPDATE dk_decision SET content=CAST(
                    json_replace(CAST(content AS TEXT), '$.record.fields.action', NULL) AS BLOB)"""
            )
        elif damage == "blank_actor":
            _ = conn.execute(
                """UPDATE dk_decision SET content=CAST(
                    json_replace(CAST(content AS TEXT), '$.record.fields.actor', '  ') AS BLOB)"""
            )
        else:
            old, changed = (
                ('"reason":"Approve."', '"reason":"Approve.","undisclosed_policy":true')
                if damage == "field"
                else (',"version":1}', ',"version":89}')
            )
            assert (
                conn.execute(
                    """UPDATE dk_decision SET content=CAST(replace(content,?,?) AS BLOB)
                    WHERE instr(content, ?) > 0""",
                    (old, changed, old),
                ).rowcount
                == 1
            )
    before = _snapshot(path)
    for client, current in ((first, model), (second, other)):
        report = await client.inspect_database()
        assert report.status == "incompatible"
        assert report.record_family == "decision"
        assert report.record_id == receipt.decision_id.value
        assert report.record_version == _ATTRIBUTION_VERSION
        assert report.codec_version == {"envelope": 89, "text": None}.get(damage, 1)
        with pytest.raises(dk.DatabaseCompatibilityError) as invalid:
            _ = await current.get_review_history(case_id=case.id)
        assert invalid.value.record_family == "decision"
        assert invalid.value.inspection == report
        assert "undisclosed_policy" not in str(invalid.value)
        with pytest.raises(dk.DatabaseCompatibilityError) as blocked:
            _ = await client.create_project(actor="other", name="new")
        assert blocked.value.inspection == report
        assert _snapshot(path) == before


@pytest.mark.parametrize(
    ("root", "field"),
    [("_BatchedDraft", "draft"), ("_ProposalBatch", "proposals[0]")],
)
async def test_malformed_batched_extraction_blocks_inspection_reads_and_writes(
    tmp_path: Path, root: str, field: str
) -> None:
    gateway = dk.LangGraphDiscoveryGateway(
        gateway=V23Gateway(),
        profile="fixture/workspace",
        directory=tmp_path / "receipts",
        proposal_batching=True,
        resumable_omissions=True,
    )
    model, source = await create_discovery_workspace(path=tmp_path, gateway=gateway)
    run = await model.discover(actor="editor", sources=(source,))
    client = dk.Client(config=dk.ClientConfiguration(base_dir=tmp_path))
    assert (await client.inspect_database()).status == "ready"
    assert run.discovery_id is not None
    path = tmp_path / ".domain-kernel/state.sqlite3"
    # The per-source bindings query reads a separate draft from the consolidated batches.
    transactions = SQLiteUnitOfWorkFactory(settings=SQLiteSettings(path=path))
    async with transactions() as transaction, transaction.begin(read_only=True):
        draft = await transaction.extraction.draft(identifier=run.discovery_id, scope=model.scope)
        assert draft.proposals
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert (
            conn.execute(
                """UPDATE dk_extraction SET result=CAST(
                    json_replace(CAST(result AS TEXT), ?, NULL) AS BLOB)
                WHERE json_extract(CAST(result AS TEXT), '$.record.record')=?""",
                (f"$.record.fields.{field}", root),
            ).rowcount
            == 1
        )
    before = _snapshot(path)

    report = await client.inspect_database()
    assert report.status == "incompatible"
    assert report.record_family == "extraction_result"
    with pytest.raises(dk.DatabaseCompatibilityError) as invalid:
        async with transactions() as transaction, transaction.begin(read_only=True):
            _ = await transaction.extraction.draft(identifier=run.discovery_id, scope=model.scope)
    assert invalid.value.inspection == report
    with pytest.raises(dk.DatabaseCompatibilityError) as blocked:
        _ = await client.create_project(actor="writer", name="unrelated")
    assert blocked.value.inspection == report
    assert _snapshot(path) == before


@pytest.mark.parametrize("mismatch", ["copied-payload", "scope", "version"])
async def test_discovery_runs_must_match_their_rows_even_after_a_cached_write(
    tmp_path: Path, mismatch: str
) -> None:
    model, source = await create_discovery_workspace(path=tmp_path, gateway=V23Gateway())
    run = await model.discover(actor="editor", sources=(source,))
    donor = run
    if mismatch == "copied-payload":
        donor = await model.discover(actor="editor", sources=(source,))
        assert donor.id != run.id
        assert donor.version == run.version
    config = dk.ClientConfiguration(base_dir=tmp_path)
    client = dk.Client(config=config)
    project = await client.get_project(name="recruitment")
    target = await project.get_model(name="locators")
    if mismatch == "scope":
        target = await project.create_model(
            actor="writer", name="other", kind=dk.ModelKind.PROPOSED, description="Other model."
        )
    _ = await client.create_project(actor="writer", name="warm")
    assert (await client.inspect_database()).status == "ready"
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert (
            conn.execute(
                """UPDATE dk_discovery_run
                SET content=(SELECT content FROM dk_discovery_run WHERE id=?),
                    model_id=?, version=? WHERE id=?""",
                (
                    donor.id.value,
                    target.scope.model_id.value,
                    run.version + 1 if mismatch == "version" else run.version,
                    run.id.value,
                ),
            ).rowcount
            == 1
        )
    before = _snapshot(path)

    report = await dk.Client(config=config).inspect_database()
    assert report.status == "incompatible"
    assert report.record_family == "discovery_run"
    assert report.record_id == run.id.value
    with pytest.raises(dk.DatabaseCompatibilityError) as invalid:
        _ = await target.get_discovery_run(run_id=run.id)
    assert invalid.value.inspection == report
    with pytest.raises(dk.DatabaseCompatibilityError) as listing:
        _ = await target.list_discovery_runs()
    assert listing.value.inspection == report
    with pytest.raises(dk.DatabaseCompatibilityError) as blocked:
        _ = await client.create_project(actor="writer", name="unrelated")
    assert blocked.value.inspection == report
    assert _snapshot(path) == before


async def test_location_error_traceback_omits_the_configured_path(tmp_path: Path) -> None:
    parent = tmp_path / "private-owner"
    parent.touch()
    path = parent / "private-user.db"
    client = dk.Client(config=dk.ClientConfiguration(database=dk.SQLite(path=path)))
    report = await client.inspect_database()
    assert report.code == "database_access"

    with pytest.raises(dk.DatabaseCompatibilityError) as refused:
        _ = await client.list_projects()
    assert refused.value.inspection == report
    trace = "".join(traceback.format_exception(refused.value))
    assert parent.name not in trace
    assert path.name not in trace


async def test_directory_creation_traceback_omits_the_configured_path(tmp_path: Path) -> None:
    parent = tmp_path / "private-directory"
    parent.symlink_to(tmp_path / "missing", target_is_directory=True)
    path = parent / "state.sqlite3"
    client = dk.Client(config=dk.ClientConfiguration(database=dk.SQLite(path=path)))
    assert (await client.inspect_database()).status == "uninitialized"

    with pytest.raises(dk.DatabaseCompatibilityError) as refused:
        await client.initialize_database()
    assert refused.value.code == "database_access"
    assert parent.name not in "".join(traceback.format_exception(refused.value))
    assert parent.is_symlink()


async def test_damaged_file_traceback_omits_driver_diagnostics(tmp_path: Path) -> None:
    path = tmp_path / "damaged.sqlite3"
    _ = path.write_bytes(b"not a database")
    client = dk.Client(config=dk.ClientConfiguration(database=dk.SQLite(path=path)))
    report = await client.inspect_database()
    assert report.status == "incompatible"

    with pytest.raises(dk.DatabaseCompatibilityError) as refused:
        _ = await client.list_projects()
    assert refused.value.inspection == report
    trace = "".join(traceback.format_exception(refused.value))
    assert "[SQL:" not in trace
    assert "sqlite3.DatabaseError" not in trace


@pytest.mark.parametrize("damage", ["foreign", "damaged", "orphan", "dangling"])
async def test_operator_location_is_never_replaced_or_repaired(tmp_path: Path, damage: str) -> None:
    path = tmp_path / "chosen.sqlite3"
    client = dk.Client(
        config=dk.ClientConfiguration(base_dir=tmp_path, database=dk.SQLite(path=path))
    )
    if damage == "foreign":
        with closing(sqlite3.connect(database=path)) as conn:
            _ = conn.execute("CREATE TABLE pragma_application_id (application_id INTEGER)")
    elif damage == "damaged":
        _ = path.write_bytes(b"SQLite format 3\x00" + bytes(200))
    elif damage == "orphan":
        _ = path.with_suffix(".sqlite3-journal").write_bytes(b"preserve")
    else:
        await client.initialize_database()
        _ = await client.create_project(actor="writer", name="original")
        with closing(sqlite3.connect(database=path)) as conn, conn:
            _ = conn.execute("PRAGMA foreign_keys=OFF")
            _ = conn.execute("DELETE FROM dk_project")
    before = _snapshot(path)
    report = await client.inspect_database()
    assert report.status in ("incompatible", "unavailable")
    with pytest.raises(dk.DatabaseCompatibilityError):
        await client.initialize_database()
    with pytest.raises(dk.DatabaseCompatibilityError):
        _ = await client.create_project(actor="writer", name="replacement")
    assert _snapshot(path) == before
    assert not (tmp_path / ".domain-kernel").exists()


async def test_wal_inspection_preserves_committed_frames_and_creates_no_companions(
    tmp_path: Path,
) -> None:
    path = tmp_path / "wal.sqlite3"
    client = dk.Client(
        config=dk.ClientConfiguration(base_dir=tmp_path, database=dk.SQLite(path=path))
    )
    await client.initialize_database()
    with closing(sqlite3.connect(database=path)) as conn:
        assert conn.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        with conn:
            _ = conn.execute("UPDATE dk_schema SET version='16'")
        before = _snapshot(path)
        assert "wal.sqlite3-wal" in before
        assert (await client.inspect_database()).code == "database_snapshot_required"
        with pytest.raises(dk.DatabaseCompatibilityError):
            await client.initialize_database()
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await client.list_projects()
        assert _snapshot(path) == before
    # SQLite checkpointed and removed both sidecars on closing the last writer.
    clean = _snapshot(path)
    assert set(clean) == {path.name}
    assert (await client.inspect_database()).code == "database_snapshot_required"
    with pytest.raises(dk.DatabaseCompatibilityError):
        await client.initialize_database()
    assert _snapshot(path) == clean


async def test_future_catalog_reports_only_a_trusted_version_table(tmp_path: Path) -> None:
    path = tmp_path / "future.sqlite3"
    client = dk.Client(
        config=dk.ClientConfiguration(base_dir=tmp_path, database=dk.SQLite(path=path))
    )
    await client.initialize_database()
    with closing(sqlite3.connect(database=path)) as conn, conn:
        _ = conn.execute("UPDATE dk_schema SET version='16'")
        _ = conn.execute("CREATE TABLE dk_new_feature (data BLOB)")
    before = _snapshot(path)
    report = await client.inspect_database()
    assert report.status == "incompatible"
    assert report.schema_version == "16"
    assert _snapshot(path) == before
    with closing(sqlite3.connect(database=path)) as conn, conn:
        _ = conn.execute("DROP TABLE dk_schema")
        _ = conn.execute("CREATE VIEW dk_schema AS SELECT 1 AS id, '77' AS version")
    before = _snapshot(path)
    report = await client.inspect_database()
    assert report.status == "incompatible"
    assert report.schema_version is None
    with pytest.raises(dk.DatabaseCompatibilityError):
        await client.initialize_database()
    assert _snapshot(path) == before


async def test_live_rollback_journal_is_preserved_during_inspection(tmp_path: Path) -> None:
    path = tmp_path / "active.sqlite3"
    client = dk.Client(
        config=dk.ClientConfiguration(base_dir=tmp_path, database=dk.SQLite(path=path))
    )
    await client.initialize_database()
    before = _snapshot(path)
    with closing(sqlite3.connect(database=path)) as writer:
        _ = writer.execute("BEGIN IMMEDIATE")
        _ = writer.execute("UPDATE dk_schema SET version='16'")
        journal = path.with_suffix(".sqlite3-journal")
        pending = journal.read_bytes()
        assert pending
        # The reader observes the last committed version. The writer still owns its changes.
        assert (await client.inspect_database()).status == "ready"
        assert writer.execute("SELECT version FROM dk_schema").fetchone() == ("16",)
        assert journal.read_bytes() == pending
        writer.rollback()
    assert _snapshot(path) == before


async def test_missing_database_is_not_recreated_by_an_existing_client(tmp_path: Path) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    client = dk.Client(config=config)
    project = await client.create_project(actor="writer", name="original")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    saved = tmp_path / "saved.sqlite3"
    _ = await asyncio.to_thread(path.rename, saved)
    with pytest.raises(dk.DatabaseCompatibilityError):
        _ = await client.list_projects()
    assert not path.exists()
    _ = await asyncio.to_thread(saved.rename, path)
    assert (await client.get_project(name=project.name)).id == project.id


async def test_definition_attribution_cannot_move_between_rows_after_cache_warmup(
    tmp_path: Path,
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    client = dk.Client(config=config)
    project = await client.create_project(actor="editor", name="fees")
    model = await project.create_model(
        actor="editor",
        name="prices",
        kind=dk.ModelKind.PROPOSED,
        description="Estimates.",
    )
    # Keep rows outstanding after the first result batch on a rejected preflight.
    for name in ("delivery", "insurance", *(f"term-{index}" for index in range(10))):
        case = await model.propose_definition(
            actor="editor",
            name=name,
            meaning=name,
            body=dk.ConceptDefinition(),
            reason="Capture local terms.",
            support=dk.ProposedSupport(origin=AUTHOR),
        )
        _ = await model.record_decision(
            actor="reviewer", case=case, decision=dk.AcceptChanges(reason="Checked.")
        )
    original = await model.get_concept(name="delivery")
    other = await model.get_concept(name="insurance")
    _ = await client.create_project(actor="editor", name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert (
            conn.execute(
                """UPDATE dk_definition_revision SET content=(
                   SELECT content FROM dk_definition_revision WHERE identity=?
                ) WHERE identity=?""",
                (other.id.value, original.id.value),
            ).rowcount
            == 1
        )
    before = _snapshot(path)
    for reader in (client, dk.Client(config=config)):
        current = await (await reader.get_project(name="fees")).get_model(name="prices")
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.get_concept(name="delivery")
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.list_definitions()
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.get_definition_history(definition_id=original.id)
        enabled = gc.isenabled()
        gc.disable()
        try:
            report = await reader.inspect_database()
            assert report.status == "incompatible"
            assert report.record_family == "definition"
            _require_unlocked(path)
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await reader.create_project(actor="editor", name="later")
            _require_unlocked(path)
        finally:
            if enabled:
                gc.enable()
        assert _snapshot(path) == before


def _require_unlocked(path: Path) -> None:
    with closing(sqlite3.connect(database=path, timeout=0)) as writer:
        _ = writer.execute("BEGIN EXCLUSIVE")
        writer.rollback()


async def test_missing_proposal_batch_blocks_replay_and_guarded_writes(tmp_path: Path) -> None:
    gateway = dk.LangGraphDiscoveryGateway(
        gateway=V23Gateway(),
        profile="fixture/workspace",
        directory=tmp_path / "receipts",
        proposal_batching=True,
        resumable_omissions=True,
    )
    model, source = await create_discovery_workspace(path=tmp_path, gateway=gateway)
    run = await model.discover(actor="editor", sources=(source,))
    assert run.discovery_id is not None
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(config=config)
    _ = await writer.create_project(actor="writer", name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert (
            conn.execute(
                """DELETE FROM dk_extraction WHERE
            json_extract(CAST(result AS TEXT), '$.record.record')='_ProposalBatch'"""
            ).rowcount
            == 1
        )
    before = _snapshot(path)
    transactions = SQLiteUnitOfWorkFactory(settings=SQLiteSettings(path=path))
    with pytest.raises(dk.DatabaseCompatibilityError) as invalid:
        async with transactions() as transaction, transaction.begin(read_only=True):
            _ = await transaction.extraction.draft(identifier=run.discovery_id, scope=model.scope)
    for client in (writer, dk.Client(config=config)):
        report = await client.inspect_database()
        assert report.record_family == "extraction_result"
        assert invalid.value.inspection == report
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await client.create_project(actor="writer", name="unrelated")
        assert _snapshot(path) == before
