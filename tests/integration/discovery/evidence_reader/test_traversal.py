"""Exercise the actual SDK page boundary over persisted, inspected captures."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk
from domain_kernel.configuration import FilesystemReader
from domain_kernel.discovery.application.value_objects.capture_selection import CaptureSelection
from tests.support.evidence_reader import LIMITS, client, ingest, prose, reading

if TYPE_CHECKING:
    from pathlib import Path

    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def test_ordered_replay_filters_and_revocation(database_backend: DatabaseBackend) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    first = await ingest(project=project, name="one", parts=prose("first", "again", "again"))
    other = await ingest(project=project, name="two", parts=prose("again"))
    selections = (
        CaptureSelection(inspected=first, role="policy"),
        CaptureSelection(inspected=other),
    )
    async with reading(backend=database_backend, selections=selections) as service:
        reader = dk.EvidenceReader(service=service)
        page = await reader.page(byte_limit=5)
        two = await reader.page(cursor=page.next_cursor, byte_limit=5)
        repeated = await reader.page(cursor=page.next_cursor, byte_limit=5)
        assert two == repeated
        with pytest.raises(dk.EvidenceReadError) as error:
            _ = await reader.page(cursor=page.next_cursor, capture_id=page.capture_id, byte_limit=5)
        assert error.value.reason is dk.EvidenceReadReason.CURSOR_SCOPE_MISMATCH
        three = await reader.page(cursor=two.next_cursor, byte_limit=5)
        four = await reader.page(cursor=three.next_cursor, byte_limit=5)
        assert four.status is dk.EvidencePageStatus.COMPLETE
        assert four.next_cursor is None
        pages = page, two, three, four
        assert len({p.entries[0].witness_id for p in pages}) == len(pages)
        assert four.entries[0].source_id == other.source_id
        assert page.entries[0].source_role == "policy"
        filtered = await reader.page(capture_id=four.capture_id, byte_limit=5)
        assert filtered == four
        assert (service.usage.reads, service.usage.delivered_bytes, service.usage.witnesses) == (
            6,
            30,
            4,
        )
        await service.lease.renew()
        assert await reader.page(cursor=page.next_cursor, byte_limit=5) == two
    with pytest.raises(dk.EvidenceReadError) as error:
        _ = await reader.page(byte_limit=5)
    assert error.value.reason is dk.EvidenceReadReason.INVOCATION_REVOKED
    async with reading(backend=database_backend, selections=selections) as fresh:
        another = dk.EvidenceReader(service=fresh)
        with pytest.raises(dk.EvidenceReadError):
            _ = await another.page(cursor=page.next_cursor, byte_limit=5)
        assert (await another.page(byte_limit=5)).entries[0].witness_id != page.entries[
            0
        ].witness_id


async def test_explicit_scope_and_limits(database_backend: DatabaseBackend) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    first = await ingest(project=project, name="one", parts=prose("secret", "café", "again"))
    selection = CaptureSelection(inspected=first, allowed=frozenset({first.evidence[1].id}))
    limits = replace(LIMITS, max_page_bytes=5, max_total_bytes=5)
    async with reading(backend=database_backend, selections=(selection,), limits=limits) as service:
        reader = dk.EvidenceReader(service=service)
        with pytest.raises(dk.EvidenceReadError) as error:
            _ = await reader.page(byte_limit=5, capture_id=dk.EvidenceCaptureId("private-canary"))
        assert "private-canary" not in str(error.value)
        with pytest.raises(dk.EvidenceReadError):
            _ = await reader.page(byte_limit=6)
        assert service.usage.reads == 0
        with pytest.raises(dk.EvidenceReadError) as error:
            _ = await reader.page(byte_limit=4)
        assert error.value.reason is dk.EvidenceReadReason.ENTRY_TOO_LARGE
        page = await reader.page(byte_limit=5)
        assert page.entries[0].part == prose("secret", "café")[1]
        assert page.status is dk.EvidencePageStatus.COMPLETE
        with pytest.raises(dk.EvidenceReadError) as error:
            _ = await reader.page(byte_limit=5)
        assert error.value.reason is dk.EvidenceReadReason.BYTE_ALLOWANCE_EXHAUSTED
        assert (service.usage.reads, service.usage.delivered_bytes) == (2, 5)


@pytest.mark.parametrize(
    ("limits", "reason", "spent"),
    [
        (replace(LIMITS, max_page_reads=1), dk.EvidenceReadReason.PAGE_READ_LIMIT, (1, 1)),
        (replace(LIMITS, max_distinct_captures=1), dk.EvidenceReadReason.CAPTURE_LIMIT, (1, 1)),
        (replace(LIMITS, max_issued_witnesses=1), dk.EvidenceReadReason.WITNESS_LIMIT, (2, 2)),
        (
            replace(LIMITS, max_total_bytes=5),
            dk.EvidenceReadReason.BYTE_ALLOWANCE_EXHAUSTED,
            (2, 2),
        ),
    ],
)
async def test_last_slot_never_produces_a_partial_page(
    database_backend: DatabaseBackend,
    limits: dk.EvidenceReadLimits,
    reason: dk.EvidenceReadReason,
    spent: tuple[int, int],
) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    a = await ingest(project=project, name="one", parts=prose("aaa"))
    b = await ingest(project=project, name="two", parts=prose("b", "bb"))
    choices = (CaptureSelection(inspected=a), CaptureSelection(inspected=b))
    async with reading(backend=database_backend, selections=choices, limits=limits) as service:
        reader = dk.EvidenceReader(service=service)
        first = await reader.page(byte_limit=3)
        assert first.status is dk.EvidencePageStatus.MORE
        with pytest.raises(dk.EvidenceReadError) as error:
            _ = await reader.page(cursor=first.next_cursor, byte_limit=3)
        assert error.value.reason is reason
        assert (service.usage.reads, service.usage.captures) == spent
        assert (service.usage.witnesses, service.usage.delivered_bytes) == (1, 3)
        assert [w.witness_id for w in service.freeze().issued] == [first.entries[0].witness_id]


async def test_last_byte_allows_a_zero_byte_continuation(
    database_backend: DatabaseBackend, tmp_path: Path
) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    first = await ingest(project=project, name="first", parts=prose("held"))
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    _ = (inputs / "guide.pdf").write_bytes(b"%PDF-1.7\n% test\n%%EOF")
    config = database_backend.config.model_copy(
        update={"readers": [FilesystemReader(name="inputs", root="inputs")]}
    )
    files = await dk.Client(config=config).get_project(name="rules")
    original = await files.ingest_source(
        actor="owner", name="file", source=dk.PDF(path="guide.pdf")
    )
    selections = (CaptureSelection(inspected=first), CaptureSelection(inspected=original))
    limits = replace(LIMITS, max_total_bytes=4, max_page_reads=2, max_distinct_captures=2)
    async with reading(backend=database_backend, selections=selections, limits=limits) as service:
        reader = dk.EvidenceReader(service=service)
        page = await reader.page(byte_limit=4)
        assert page.status is dk.EvidencePageStatus.MORE
        assert page.next_cursor is not None
        before = service.usage
        terminal = await reader.page(byte_limit=4, cursor=page.next_cursor)
        assert terminal.status is dk.EvidencePageStatus.INCOMPLETE
        assert terminal.consumed_bytes == 0
        assert terminal.entries == ()
        assert terminal.next_cursor is None
        assert service.usage == replace(before, reads=2, captures=2)
        with pytest.raises(dk.EvidenceReadError) as error:
            _ = await reader.page(byte_limit=4, cursor=page.next_cursor)
        assert error.value.reason is dk.EvidenceReadReason.PAGE_READ_LIMIT


async def test_invalid_continuations_are_never_admitted(database_backend: DatabaseBackend) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    capture = await ingest(project=project, name="one", parts=prose("a", "b"))
    async with reading(
        backend=database_backend, selections=(CaptureSelection(inspected=capture),)
    ) as service:
        reader = dk.EvidenceReader(service=service)
        first = await reader.page(byte_limit=1)
        assert first.next_cursor is not None
        before = service.usage
        for cursor, size, reason in (
            (dk.EvidenceCursor("malformed"), 1, dk.EvidenceReadReason.INVALID_CURSOR),
            (
                dk.EvidenceCursor(first.next_cursor.value + "0"),
                1,
                dk.EvidenceReadReason.INVALID_CURSOR,
            ),
            (first.next_cursor, 2, dk.EvidenceReadReason.CURSOR_SCOPE_MISMATCH),
            (None, 0, dk.EvidenceReadReason.INVALID_BYTE_LIMIT),
            (None, LIMITS.max_page_bytes + 1, dk.EvidenceReadReason.PAGE_LIMIT_EXCEEDED),
        ):
            with pytest.raises(dk.EvidenceReadError) as failure:
                _ = await reader.page(cursor=cursor, byte_limit=size)
            assert failure.value.reason is reason
        assert service.usage == before
        assert (
            await reader.page(cursor=first.next_cursor, byte_limit=1)
        ).status is dk.EvidencePageStatus.COMPLETE


async def test_reject_foreign_project_duplicate_and_unknown_citation(
    database_backend: DatabaseBackend,
) -> None:
    sdk = client(backend=database_backend)
    p = await sdk.create_project(actor="owner", name="local")
    q = await sdk.create_project(actor="owner", name="other")
    one = CaptureSelection(inspected=await ingest(project=p, name="one", parts=prose("a")))
    other = CaptureSelection(inspected=await ingest(project=q, name="two", parts=prose("secret")))
    for choices in (
        (one, other),
        (one, one),
        (replace(one, allowed=frozenset({other.inspected.evidence[0].id})),),
    ):
        with pytest.raises(dk.EvidenceReadError) as failure:
            async with reading(backend=database_backend, selections=choices):
                pytest.fail("The manifest must never become live.")
        assert failure.value.reason is dk.EvidenceReadReason.CAPTURE_NOT_AUTHORIZED
        assert "secret" not in str(failure.value)
