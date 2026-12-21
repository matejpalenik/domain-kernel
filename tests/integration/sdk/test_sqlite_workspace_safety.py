"""Refusal must preserve the main file and every recovery companion."""

from __future__ import annotations

import asyncio
import os
import sqlite3
import stat
import sys
import threading
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine

from domain_kernel import (
    Client,
    ClientConfiguration,
    DatabaseCompatibilityError,
    ProjectId,
    ProjectInfo,
    SQLite,
)
from domain_kernel._database import SchemaManager, SQLiteSettings, SQLiteUnitOfWorkFactory

_WAL_HEADER_BYTES = 32
_JOURNAL_LOOKUPS_AFTER_UNLINK = 2
pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


def _snapshot(path: Path) -> dict[str, bytes]:
    return {entry.name: entry.read_bytes() for entry in path.parent.iterdir()}


async def _interrupt(*, path: Path, mode: str) -> None:
    script = """
import os
import sqlite3
import sys

connection = sqlite3.connect(database=sys.argv[1])
if sys.argv[2] == "wal":
    assert connection.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
    connection.execute("PRAGMA wal_autocheckpoint=0")
    connection.execute("UPDATE dk_schema SET version='17'")
    connection.commit()
else:
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute("PRAGMA cache_size=3")
    connection.execute("BEGIN IMMEDIATE")
    connection.execute("UPDATE dk_project SET display_name=hex(zeroblob(72000))")
os._exit(0)
"""
    child = await asyncio.create_subprocess_exec(sys.executable, "-c", script, str(path), mode)
    assert await child.wait() == 0
    if mode == "wal":
        assert path.with_name(path.name + "-wal").stat().st_size > _WAL_HEADER_BYTES
    else:
        journal = path.with_name(path.name + "-journal").read_bytes()
        assert journal.startswith(bytes.fromhex("d9d505f920a163d7"))


@pytest.mark.parametrize("layout", ["direct", "link", "alias", "hardlink"])
@pytest.mark.parametrize("explicit", [True, False])
async def test_empty_main_with_recovery_data_is_never_initialized(
    tmp_path: Path, layout: str, *, explicit: bool
) -> None:
    source = tmp_path / "source.db"
    author = Client(
        actor="writer", config=ClientConfiguration(base_dir=tmp_path, database=SQLite(path=source))
    )
    await author.initialize_database()
    _ = await author.create_project(name="original")
    await _interrupt(path=source, mode="rollback")
    base = tmp_path / "copy"
    path = base / ".domain-kernel/state.sqlite3"
    path.parent.mkdir(parents=True)
    target = path if layout == "direct" else path.with_name("target.db")
    target.touch()
    if layout == "hardlink":
        path.hardlink_to(target)
    elif layout != "direct":
        path.symlink_to(target.name)
    journal_base = path if layout == "alias" else target
    _ = journal_base.with_name(journal_base.name + "-journal").write_bytes(
        source.with_name("source.db-journal").read_bytes()
    )
    before = _snapshot(path)
    config = (
        ClientConfiguration(base_dir=base, database=SQLite(path=path))
        if explicit
        else ClientConfiguration(base_dir=base)
    )
    client = Client(actor="writer", config=config)
    inspection = await client.inspect_database()
    assert _snapshot(path) == before
    other = Client(actor="writer", config=config)
    operation = other.initialize_database if explicit else other.list_projects
    with pytest.raises(DatabaseCompatibilityError) as refused:
        _ = await operation()
    assert refused.value.code == inspection.code == "database_snapshot_required"
    assert _snapshot(path) == before
    if layout in {"alias", "link"}:
        assert path.readlink().name == target.name


@pytest.mark.parametrize("suffix", ["-journal", "-wal", "-shm"])
async def test_dangling_companion_is_not_an_empty_location(tmp_path: Path, suffix: str) -> None:
    path = tmp_path / "workspace.db"
    sidecar = path.with_name(path.name + suffix)
    destination = tmp_path / "absent"
    sidecar.symlink_to(destination)
    client = Client(config=ClientConfiguration(base_dir=tmp_path, database=SQLite(path=path)))
    report = await client.inspect_database()
    with pytest.raises(DatabaseCompatibilityError) as refused:
        await client.initialize_database()
    assert report.code == refused.value.code == "database_snapshot_required"
    assert sidecar.readlink() == destination
    assert not destination.exists()
    assert not path.exists()


@pytest.mark.parametrize("replacement", ["absent", "hardlink", "ambiguous"])
async def test_commit_can_unlink_a_rollback_journal_during_lookup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replacement: str
) -> None:
    config = ClientConfiguration(base_dir=tmp_path)
    client = Client(config=config)
    await client.initialize_database()
    path = tmp_path / ".domain-kernel/state.sqlite3"
    journal = path.with_name(path.name + "-journal")
    if replacement == "hardlink":
        other = tmp_path / "other"
        _ = other.write_bytes(b"preserve")
        journal.hardlink_to(other)
    before = _snapshot(path)
    original = Path.lstat
    lookups = 0

    def during_unlink(location: Path, /) -> os.stat_result:
        nonlocal lookups
        if location == journal:
            lookups += 1
            if lookups == 1 or replacement == "ambiguous":
                # The kernel resolved the journal before the writer removed its last link.
                return os.stat_result((stat.S_IFREG, 0, 0, 0, 0, 0, 0, 0, 0, 0))
        return original(location)

    monkeypatch.setattr(Path, "lstat", during_unlink)
    report = await client.inspect_database()
    if replacement == "absent":
        assert report.status == "ready"
    else:
        assert report.code == "database_snapshot_required"
    assert lookups == _JOURNAL_LOOKUPS_AFTER_UNLINK
    assert _snapshot(path) == before


async def test_symlink_to_clean_workspace_reopens_the_same_file(tmp_path: Path) -> None:
    target = tmp_path / "workspace.db"
    client = Client(
        actor="writer", config=ClientConfiguration(base_dir=tmp_path, database=SQLite(path=target))
    )
    await client.initialize_database()
    project = await client.create_project(name="original")
    alias = tmp_path / "alias.db"
    alias.symlink_to(target.name)
    reader = Client(
        actor="writer", config=ClientConfiguration(base_dir=tmp_path, database=SQLite(path=alias))
    )
    assert (await reader.inspect_database()).status == "ready"
    assert (await reader.get_project(name="original")).id == project.id
    _ = await reader.create_project(name="next")
    assert (await client.get_project(name="next")).name == "next"
    assert alias.readlink().name == target.name


@pytest.mark.parametrize("read_only", [True, False])
@pytest.mark.parametrize("mode", ["wal", "checkpointed", "rollback"])
async def test_transaction_rechecks_recovery_state_after_preparation(
    tmp_path: Path, mode: str, *, read_only: bool
) -> None:
    config = ClientConfiguration(base_dir=tmp_path)
    _ = await Client(actor="writer", config=config).create_project(name="original")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    factory = SQLiteUnitOfWorkFactory(settings=SQLiteSettings(path=path))
    async with factory() as transaction:
        if mode == "checkpointed":
            with closing(sqlite3.connect(database=path)) as conn:
                assert conn.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
            assert not path.with_name(path.name + "-wal").exists()
        else:
            await _interrupt(path=path, mode=mode)
        before = _snapshot(path)
        assert (
            await Client(actor="writer", config=config).inspect_database()
        ).code == "database_snapshot_required"
        assert _snapshot(path) == before
        with pytest.raises(DatabaseCompatibilityError) as refused:
            async with transaction.begin(read_only=read_only):
                pytest.fail("Business SQL must not run on an ambiguous workspace")
        assert refused.value.code == "database_snapshot_required"
    assert _snapshot(path) == before


@pytest.mark.parametrize("index_last", [False, True])
async def test_extra_catalog_object_cannot_hide_behind_an_index(
    tmp_path: Path, *, index_last: bool
) -> None:
    config = ClientConfiguration(base_dir=tmp_path)
    original = Client(actor="writer", config=config)
    await original.initialize_database()
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        _ = conn.execute(
            "CREATE TRIGGER dk_audit_model_order AFTER UPDATE ON dk_model BEGIN SELECT 1; END"
        )
        if index_last:
            definitions: list[tuple[str]] = conn.execute(
                "SELECT sql FROM sqlite_schema WHERE name='dk_audit_model_order' AND type='index'"
            ).fetchall()
            [(ddl,)] = definitions
            _ = conn.execute("DROP INDEX dk_audit_model_order")
            _ = conn.execute(ddl)
    before = _snapshot(path)
    for client in (original, Client(actor="writer", config=config)):
        assert (await client.inspect_database()).code == "database_format"
        with pytest.raises(DatabaseCompatibilityError):
            await client.initialize_database()
        with pytest.raises(DatabaseCompatibilityError):
            _ = await client.create_project(name="forbidden")
        assert _snapshot(path) == before


async def test_explicit_database_in_configuration_copy_requires_setup(tmp_path: Path) -> None:
    path = tmp_path / "operator.db"
    config = ClientConfiguration(base_dir=tmp_path).model_copy(
        update={"database": SQLite(path=path)}
    )
    with pytest.raises(DatabaseCompatibilityError) as refused:
        _ = await Client(config=config).list_projects()
    assert refused.value.code == "database_uninitialized"
    assert not path.exists()


@pytest.mark.parametrize("initialize", [True, False])
async def test_maintenance_observation_prevents_implicit_recreation(
    tmp_path: Path, *, initialize: bool
) -> None:
    config = ClientConfiguration(base_dir=tmp_path)
    _ = await Client(actor="writer", config=config).create_project(name="original")
    client = Client(actor="writer", config=config)
    if initialize:
        await client.initialize_database()
    else:
        assert (await client.inspect_database()).status == "ready"
    path = tmp_path / ".domain-kernel/state.sqlite3"
    _ = path.rename(tmp_path / "original")
    with pytest.raises(DatabaseCompatibilityError) as refused:
        _ = await client.list_projects()
    assert refused.value.code == "database_uninitialized"
    assert not path.exists()
    await client.initialize_database()
    assert not (await client.list_projects()).items


async def test_busy_commit_is_translated_after_rollback(tmp_path: Path) -> None:
    path = tmp_path / "workspace.db"
    settings = SQLiteSettings(path=path, busy_timeout=0.05)
    await SchemaManager(settings=settings).initialize()
    config = ClientConfiguration(base_dir=tmp_path, database=SQLite(path=path))
    factory = SQLiteUnitOfWorkFactory(settings=settings)
    before = _snapshot(path)
    async with factory() as transaction:
        with closing(sqlite3.connect(database=path)) as owner:
            _ = owner.execute("BEGIN")
            assert owner.execute("SELECT COUNT(*) FROM dk_project").fetchall() == [(0,)]
            with pytest.raises(DatabaseCompatibilityError) as refused:
                async with transaction.begin():
                    await transaction.projects.create(
                        project=ProjectInfo(
                            id=ProjectId(value="test"),
                            name="retry",
                            display_name="Retry",
                            created_at=datetime.now(tz=UTC),
                        )
                    )
            assert refused.value.code == "database_busy"
            assert refused.value.retryable
    assert _snapshot(path) == before
    assert not (await Client(actor="writer", config=config).list_projects()).items
    _ = await Client(actor="writer", config=config).create_project(name="retry")


@pytest.mark.parametrize("explicit", [True, False])
@pytest.mark.parametrize("content", [b"X", b"\0", b"SQLite format 3\0"])
async def test_partial_header_is_not_an_empty_file(
    tmp_path: Path, content: bytes, *, explicit: bool
) -> None:
    path = tmp_path / ".domain-kernel/state.sqlite3"
    path.parent.mkdir()
    _ = path.write_bytes(content)
    config = (
        ClientConfiguration(base_dir=tmp_path, database=SQLite(path=path))
        if explicit
        else ClientConfiguration(base_dir=tmp_path)
    )
    report = await Client(config=config).inspect_database()
    client = Client(config=config)
    operation = client.initialize_database if explicit else client.list_projects
    with pytest.raises(DatabaseCompatibilityError) as error:
        _ = await operation()
    assert report.code == error.value.code == "database_format"
    assert _snapshot(path) == {path.name: content}


@pytest.mark.parametrize("damage", ["short", "tail", "extra-page", "none"])
async def test_empty_catalog_requires_the_exact_physical_page_inventory(
    tmp_path: Path, damage: str
) -> None:
    path = tmp_path / "empty.db"
    with closing(sqlite3.connect(database=path)) as conn:
        _ = conn.execute("PRAGMA user_version=0")
    original = path.read_bytes()
    assert original.startswith(b"SQLite format 3\0")
    damaged = {
        "short": original[: len(original) // 2],
        "tail": original + b"kept bytes",
        "extra-page": original + bytes(len(original)),
        "none": original,
    }[damage]
    _ = path.write_bytes(damaged)
    config = ClientConfiguration(base_dir=tmp_path, database=SQLite(path=path))
    report = await Client(config=config).inspect_database()
    if damage == "none":
        assert report.status == "uninitialized"
        await Client(config=config).initialize_database()
        assert (await Client(config=config).inspect_database()).status == "ready"
    else:
        with pytest.raises(DatabaseCompatibilityError):
            await Client(config=config).initialize_database()
        assert report.status == "incompatible"
        assert _snapshot(path) == {path.name: damaged}


@pytest.mark.parametrize("size", [1, 23, 4096])
async def test_populated_catalog_cannot_claim_undeclared_bytes(tmp_path: Path, size: int) -> None:
    config = ClientConfiguration(base_dir=tmp_path)
    writer = Client(actor="writer", config=config)
    _ = await writer.create_project(name="original")
    assert (await writer.inspect_database()).status == "ready"
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with path.open(mode="ab") as stream:
        _ = stream.write(b"x" * size)
    before = _snapshot(path)
    for client in (writer, Client(actor="writer", config=config)):
        with pytest.raises(DatabaseCompatibilityError) as failure:
            _ = await client.create_project(name="later", display_name="A" * 12000)
        assert failure.value.code == "database_format"
        assert (await client.inspect_database()).code == "database_format"
        with pytest.raises(DatabaseCompatibilityError):
            await client.initialize_database()
        with pytest.raises(DatabaseCompatibilityError):
            _ = await client.list_projects()
        assert _snapshot(path) == before


async def test_second_client_waits_for_a_slow_winner(tmp_path: Path) -> None:
    config = ClientConfiguration(base_dir=tmp_path)
    winner = threading.Event()
    release = threading.Event()

    def hold_first_table(
        _connection: object,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _many: object,
        /,
    ) -> None:
        if not winner.is_set() and statement.strip().startswith("CREATE TABLE"):
            winner.set()
            assert release.wait(timeout=5)

    event.listen(Engine, "after_cursor_execute", hold_first_table)
    first = asyncio.create_task(
        asyncio.to_thread(asyncio.run, Client(config=config).initialize_database())
    )
    try:
        assert await asyncio.to_thread(winner.wait, 5)
        path = tmp_path / ".domain-kernel/state.sqlite3"
        assert path.stat().st_size == 0
        assert path.with_name(path.name + "-journal").exists()
        other = asyncio.create_task(Client(config=config).list_projects())
        # Keep the real writer active beyond the old 250 ms cutoff.
        done, _ = await asyncio.wait((other,), timeout=0.5)
        release.set()
        assert not (await other).items
        assert not done
    finally:
        release.set()
        event.remove(Engine, "after_cursor_execute", hold_first_table)
        await first
    assert (await Client(config=config).inspect_database()).status == "ready"
