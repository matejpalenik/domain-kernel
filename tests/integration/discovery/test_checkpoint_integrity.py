"""Exercise source checkpoints independently of the consolidated discovery result."""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import closing
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk
from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from tests.support.discovery.create_discovery_workspace import create_discovery_workspace
from tests.support.discovery.v23_gateway import V23Gateway

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


def _run(*, conn: sqlite3.Connection, result: dk.DiscoveryResult) -> DiscoveryRun:
    rows: list[tuple[bytes]] = conn.execute(
        "SELECT content FROM dk_discovery_run WHERE id=?", (result.id.value,)
    ).fetchall()
    ((content,),) = rows
    run = RecordCodec.decode(content=content, expected=DiscoveryRun)
    assert run.snapshot == result
    return run


def _extraction(
    *, conn: sqlite3.Connection, identifier: dk.DiscoveryDraftId
) -> tuple[ExtractionIntent, dk.DiscoveryDraft]:
    rows: list[tuple[bytes, bytes]] = conn.execute(
        "SELECT intent, result FROM dk_extraction WHERE identity=?", (identifier.value,)
    ).fetchall()
    ((intent, result),) = rows
    return (
        RecordCodec.decode(content=intent, expected=ExtractionIntent),
        RecordCodec.decode(content=result, expected=dk.DiscoveryDraft),
    )


@pytest.mark.parametrize(
    "damage", ["foreign", "missing", "pending", "source", "aggregate", "partial"]
)
async def test_each_checkpoint_requires_its_completed_source_extraction(
    tmp_path: Path, damage: str
) -> None:
    gateway = V23Gateway()
    model, source = await create_discovery_workspace(path=tmp_path, gateway=gateway)
    first = await model.discover(actor="editor", sources=[source], idempotency_key="first")
    assert first.discovery_id is not None
    other = await model.discover(actor="editor", sources=[source], idempotency_key="next")
    config = dk.ClientConfiguration(base_dir=tmp_path, model_gateway=gateway)
    writer = dk.Client(config=config)
    _ = await writer.create_project(actor="writer", name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        run = _run(conn=conn, result=first)
        (task,) = run.tasks
        assert task.draft_id is not None
        if damage == "pending":
            _ = conn.execute(
                "UPDATE dk_extraction SET result=NULL WHERE identity=?", (task.draft_id.value,)
            )
        elif damage == "source":
            # Keep the draft and intent consistent with each other but not with the task.
            intent, draft = _extraction(conn=conn, identifier=task.draft_id)
            wrong = (replace(source, byte_length=source.byte_length + 1),)
            _ = conn.execute(
                "UPDATE dk_extraction SET intent=?, result=? WHERE identity=?",
                (
                    RecordCodec.encode(value=replace(intent, source_revisions=wrong)),
                    RecordCodec.encode(value=replace(draft, source_revisions=wrong)),
                    task.draft_id.value,
                ),
            )
        else:
            (donor,) = _run(conn=conn, result=other).tasks
            assert donor.draft_id is not None
            replacement = {
                "foreign": donor.draft_id,
                "aggregate": first.discovery_id,
                "missing": dk.DiscoveryDraftId(value="missing"),
                "partial": dk.DiscoveryDraftId(value="missing"),
            }[damage]
            if damage == "partial":
                run = replace(
                    run,
                    snapshot=replace(
                        first,
                        status=dk.RunStatus.RECONCILING,
                        discovery_id=None,
                        reconciliation_id=None,
                    ),
                )
            changed = replace(run, tasks=(replace(task, draft_id=replacement),))
            _ = conn.execute(
                "UPDATE dk_discovery_run SET content=? WHERE id=?",
                (RecordCodec.encode(value=changed), first.id.value),
            )
        assert conn.execute("SELECT changes()").fetchone() == (1,)

    before = await asyncio.to_thread(path.read_bytes)
    requests = tuple(gateway.requests)
    for client in (writer, dk.Client(config=config)):
        report = await client.inspect_database()
        assert report.record_family == "discovery_run"
        assert report.record_id == first.id.value
        current = await (await client.get_project(name="recruitment")).get_model(name="locators")
        assert await current.get_discovery_run(run_id=other.id) == other
        with pytest.raises(dk.DatabaseCompatibilityError) as invalid:
            _ = await current.get_discovery_coverage(run_id=first.id, source=source)
        assert invalid.value.inspection == report
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.list_discovery_runs()
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.discover(actor="editor", sources=[source], idempotency_key="first")
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await client.create_project(actor="writer", name="forbidden")
    assert tuple(gateway.requests) == requests
    assert before == await asyncio.to_thread(path.read_bytes)


@pytest.mark.parametrize("damage", ["alignment", "both"])
async def test_completed_discovery_requires_the_consolidated_alignment(
    tmp_path: Path, damage: str
) -> None:
    gateway = V23Gateway()
    model, source = await create_discovery_workspace(path=tmp_path, gateway=gateway)
    result = await model.discover(actor="editor", sources=[source], idempotency_key="first")
    assert result.status is dk.RunStatus.NEEDS_REVIEW
    assert result.discovery_id is not None
    assert result.reconciliation_id is not None
    client = dk.Client(config=dk.ClientConfiguration(base_dir=tmp_path))
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        run = _run(conn=conn, result=result)
        changed = replace(
            result,
            discovery_id=None if damage == "both" else result.discovery_id,
            reconciliation_id=None,
        )
        assert (
            conn.execute(
                "UPDATE dk_discovery_run SET content=? WHERE id=?",
                (RecordCodec.encode(value=replace(run, snapshot=changed)), result.id.value),
            ).rowcount
            == 1
        )

    before = await asyncio.to_thread(path.read_bytes)
    requests = tuple(gateway.requests)
    report = await client.inspect_database()
    assert report.record_family == "discovery_run"
    assert report.record_id == result.id.value
    with pytest.raises(dk.DatabaseCompatibilityError) as invalid:
        _ = await model.get_discovery_run(run_id=result.id)
    assert invalid.value.inspection == report
    with pytest.raises(dk.DatabaseCompatibilityError):
        _ = await model.list_discovery_runs()
    with pytest.raises(dk.DatabaseCompatibilityError):
        _ = await model.discover(actor="editor", sources=[source], idempotency_key="first")
    assert tuple(gateway.requests) == requests
    assert before == await asyncio.to_thread(path.read_bytes)


async def test_source_alignment_cannot_replace_the_consolidated_pair(tmp_path: Path) -> None:
    gateway = V23Gateway()
    model, source = await create_discovery_workspace(path=tmp_path, gateway=gateway)
    result = await model.discover(actor="editor", sources=[source], idempotency_key="run")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn:
        run = _run(conn=conn, result=result)
    source_id = run.tasks[0].draft_id
    assert source_id is not None
    assert source_id != result.discovery_id
    other = await model.propose_alignment(actor="editor", discovery_id=source_id)
    assert other.id != result.reconciliation_id
    config = dk.ClientConfiguration(base_dir=tmp_path, model_gateway=gateway)
    writer = dk.Client(config=config)
    _ = await writer.create_project(actor="writer", name="warm")
    assert await model.get_discovery_run(run_id=result.id) == result
    with closing(sqlite3.connect(database=path)) as conn, conn:
        changed = replace(result, discovery_id=source_id, reconciliation_id=other.id)
        assert (
            conn.execute(
                "UPDATE dk_discovery_run SET content=? WHERE id=?",
                (RecordCodec.encode(value=replace(run, snapshot=changed)), result.id.value),
            ).rowcount
            == 1
        )
    before = await asyncio.to_thread(path.read_bytes)
    requests = tuple(gateway.requests)
    for client in (writer, dk.Client(config=config)):
        report = await client.inspect_database()
        assert report.record_family == "discovery_run"
        assert report.record_id == result.id.value
        current = await (await client.get_project(name="recruitment")).get_model(name="locators")
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.get_discovery_run(run_id=result.id)
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.list_discovery_runs()
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.discover(actor="editor", sources=[source], idempotency_key="run")
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await client.create_project(actor="writer", name="forbidden")
        assert tuple(gateway.requests) == requests
        assert before == await asyncio.to_thread(path.read_bytes)


@pytest.mark.parametrize("legacy", [False, True])
async def test_source_checkpoint_can_await_alignment(tmp_path: Path, *, legacy: bool) -> None:
    model, source = await create_discovery_workspace(path=tmp_path, gateway=V23Gateway())
    result = await model.discover(actor="editor", sources=[source])
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        run = _run(conn=conn, result=result)
        (task,) = run.tasks
        assert task.draft_id is not None
        # Before v23, advancing a single source also exposed its draft on the run.
        pending = replace(
            result,
            status=dk.RunStatus.RECONCILING,
            discovery_id=task.draft_id if legacy else None,
            reconciliation_id=None,
        )
        checkpoint = replace(
            run, snapshot=pending, schema_version=None if legacy else run.schema_version
        )
        _ = conn.execute(
            "UPDATE dk_discovery_run SET content=? WHERE id=?",
            (RecordCodec.encode(value=checkpoint), result.id.value),
        )

    client = dk.Client(config=dk.ClientConfiguration(base_dir=tmp_path))
    assert (await client.inspect_database()).status == "ready"
    assert await model.get_discovery_run(run_id=result.id) == pending


async def test_continuation_can_reuse_a_completed_source_checkpoint(tmp_path: Path) -> None:
    model, first = await create_discovery_workspace(path=tmp_path, gateway=V23Gateway())
    client = dk.Client(config=dk.ClientConfiguration(base_dir=tmp_path))
    project = await client.get_project(name="recruitment")
    second = await project.ingest_source(
        actor="editor",
        name="followup",
        source=dk.Statement(
            text="Codes support provision lookup.",
            speaker=dk.Person(id=dk.PersonId(value="clerk"), name="Ari", role="Clerk"),
            context="Lookup codes",
            form=dk.StatementForm.QUOTATION,
            intent=dk.StatementIntent.ASSERTION,
        ),
    )
    parent = await model.discover(actor="editor", sources=[first, second.revision])
    path = tmp_path / ".domain-kernel/state.sqlite3"
    # The scripted gateway emits no omissions. Supply a deferred span on just the second source.
    with closing(sqlite3.connect(database=path)) as conn, conn:
        retained, pending = _run(conn=conn, result=parent).tasks
        assert retained.draft_id is not None
        assert pending.draft_id is not None
        _, draft = _extraction(conn=conn, identifier=pending.draft_id)
        window = dk.DiscoveryWindow(
            evidence=second.evidence[0], start=0, end=5, completed=False, reason="Deferred."
        )
        coverage = dk.DiscoveryCoverage(source=second.revision, windows=(window,))
        _ = conn.execute(
            "UPDATE dk_extraction SET result=? WHERE identity=?",
            (RecordCodec.encode(value=replace(draft, coverage=(coverage,))), draft.id.value),
        )

    child = await model.continue_discovery(actor="next", run_id=parent.id)
    assert child.parent_run_id == parent.id
    with closing(sqlite3.connect(database=path)) as conn:
        inherited, resumed = _run(conn=conn, result=child).tasks
        assert inherited == retained
        assert resumed.draft_id is not None
        assert resumed.draft_id != pending.draft_id
    assert (await client.inspect_database()).status == "ready"
    assert await model.get_discovery_run(run_id=child.id) == child
    assert await model.get_discovery_coverage(run_id=child.id, source=first) is None
