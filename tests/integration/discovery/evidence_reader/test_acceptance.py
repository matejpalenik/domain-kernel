"""Traverse a controlled mixed corpus against an inventory fixed before opening the reader."""

from __future__ import annotations

import hashlib
import json
import weakref
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, final

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine

import domain_kernel as dk
from domain_kernel.configuration import FilesystemReader, InferencePolicy
from domain_kernel.discovery.application.services.seal_evidence_service import SealEvidenceService
from domain_kernel.discovery.application.value_objects.capture_selection import CaptureSelection
from domain_kernel.discovery.application.value_objects.cell_claim import CellClaim
from domain_kernel.discovery.application.value_objects.witness_claim import WitnessClaim
from tests.support.evidence_reader import reading

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Iterator
    from pathlib import Path

    from domain_kernel.discovery.application.services.read_evidence_service import (
        ReadEvidenceService,
    )
    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

_ITEM = 16_384
_PAGE = 32_768
_CONTEXT = InferencePolicy(max_input_bytes=32_768)
_CAPTURES = 32
_ITEMS = 8
_GAP = dk.CoverageUnit(
    locator=dk.DocumentSpan(page=2, start=0, end=1), status=dk.CoverageStatus.UNSUPPORTED
)


def _table_bytes(value: str) -> bytes:
    """Independent literal wire oracle for a typed integer and string."""
    return json.dumps(
        {
            "kind": "table",
            "locator": {
                "kind": "document_span",
                "page": 1,
                "section": None,
                "start": 114688,
                "end": 131072,
            },
            "name": "fees",
            "columns": ["key", "rate"],
            "rows": [[{"kind": "integer", "value": 1}, {"kind": "string", "value": value}]],
            "row_locators": [],
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _recipe(document: int, index: int) -> dk.ParsedText | dk.ParsedTable:
    locator = dk.DocumentSpan(page=1, start=index * _ITEM, end=(index + 1) * _ITEM)
    if index == _ITEMS - 1:
        cell = "X" * (_ITEM - len(_table_bytes("")))
        return dk.ParsedTable(
            name="fees", locator=locator, columns=("key", "rate"), rows=((1, cell),)
        )
    topic = "target" if (document, index) in {(0, 0), (31, 6)} else "same"
    return dk.ParsedText(text=topic.ljust(_ITEM, "."), locator=locator)


@final
class CollectionParser:
    """Produce reverse-ordered passages and tables from benign numbered originals."""

    parser_id: str = "controlled"
    parser_version: str = "1"

    def __init__(self) -> None:
        """Track materializations without holding on to their contents."""
        self.loads: list[int] = []
        self.parts: list[weakref.ReferenceType[dk.ParsedText | dk.ParsedTable]] = []

    def parse(
        self,
        *,
        content: dk.AcquiredSource,
        descriptor: dk.FileDescriptor,
        limits: dk.ProcessingLimits,
    ) -> Iterator[dk.ParsedText | dk.ParsedTable | dk.CoverageUnit]:
        """Expand one small test marker into eight independently measured entries."""
        assert isinstance(descriptor, dk.PDF)
        document = int(content.stream.read(size=limits.max_source_bytes).splitlines()[1])
        self.loads.append(document)
        if document == _CAPTURES - 1:
            yield _GAP
        for index in reversed(range(_ITEMS)):
            part = _recipe(document, index)
            self.parts.append(weakref.ref(part))
            yield part


@final
class _Connections:
    def __init__(self) -> None:
        self.open = 0
        self.total = 0

    def checkout(self, *_args: object) -> None:
        self.open += 1
        self.total += 1

    def checkin(self, *_args: object) -> None:
        self.open -= 1

    def check_statement(
        self, _conn: object, _cursor: object, statement: str, *_args: object
    ) -> None:
        assert statement.lstrip().split()[0].upper() not in {
            "INSERT",
            "DELETE",
            "UPDATE",
            "REPLACE",
        }

    @asynccontextmanager
    async def track(self) -> AsyncGenerator[None]:
        event.listen(Engine, "checkout", self.checkout)
        event.listen(Engine, "checkin", self.checkin)
        event.listen(Engine, "before_cursor_execute", self.check_statement)
        try:
            yield
        finally:
            event.remove(Engine, "before_cursor_execute", self.check_statement)
            event.remove(Engine, "checkin", self.checkin)
            event.remove(Engine, "checkout", self.checkout)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:20]


type Inventory = list[tuple[str, str, list[str]]]


async def ingest_inventory(
    database_backend: DatabaseBackend, tmp_path: Path, *, count: int = _CAPTURES
) -> tuple[
    dk.ClientConfiguration,
    dk.ClientIntegrations,
    CollectionParser,
    tuple[CaptureSelection, ...],
    dk.EvidenceCaptureId,
    Inventory,
]:
    """Set expected identities and locators before any authorized traversal."""
    root = tmp_path / "inputs"
    root.mkdir()
    config = database_backend.config.model_copy(
        update={"readers": [FilesystemReader(name="inputs", root="inputs")]}
    )
    parser = CollectionParser()
    adapters = dk.ClientIntegrations(format_parsers={"pdf": parser})
    project = await dk.Client(config=config, integrations=adapters).create_project(
        actor="owner", name="rules"
    )
    selections: list[CaptureSelection] = []
    inventory: list[tuple[str, str, list[str]]] = []
    for doc in range(count + 1):
        path = root / f"guide-{doc}.pdf"
        _ = path.write_bytes(f"%PDF-1.7\n{doc}\n%%EOF".encode())
        outcome = await project.ingest_source(
            actor="owner", name=f"guide-{doc}", source=dk.PDF(path=path.name)
        )
        selections.append(CaptureSelection(inspected=outcome, role="policy"))
        ids = {e.locator: e.id.value for e in outcome.evidence}
        assert len(ids) == _ITEMS
        inventory.append(
            (
                outcome.source_id.value,
                outcome.revision_id.value,
                [ids[_recipe(doc, i).locator] for i in range(_ITEMS)],
            )
        )
    excluded = selections.pop()
    _ = inventory.pop()
    async with reading(
        backend=database_backend, config=config, integrations=adapters, selections=(excluded,)
    ) as outside:
        denied = outside.manifest.captures[0].id
    parser.loads.clear()
    parser.parts.clear()
    return config, adapters, parser, tuple(selections), denied, inventory


@dataclass
class _Observed:
    inventory: Inventory
    db: _Connections
    parser: CollectionParser
    cursors: set[dk.EvidenceCursor] = field(default_factory=set)
    pages: list[tuple[str | None, str | None, list[str]]] = field(default_factory=list)
    witnesses: dict[dk.IssuedWitnessId, str] = field(default_factory=dict)
    selected: list[dk.IssuedWitnessId] = field(default_factory=list)
    replay: dk.EvidenceCursor | None = None

    async def traverse(self, reader: dk.EvidenceReader, manifest: dk.EvidenceManifest) -> None:
        cursor: dk.EvidenceCursor | None = None
        for page_no in range(128):
            doc, pair = divmod(page_no, 4)
            page = await reader.page(cursor=cursor, byte_limit=_PAGE)
            assert self.db.open == 0
            assert self.db.total > 0
            assert self.parser.loads == list(range(doc + 1))
            assert page.consumed_bytes == _PAGE
            assert len(page.entries) == _PAGE // _ITEM
            assert page.capture_id == manifest.captures[doc].id
            assert page.coverage is not None
            assert (_GAP in page.coverage) == (doc == _CAPTURES - 1)
            expected_source, expected_revision, ids = self.inventory[doc]
            for i, entry in enumerate(page.entries, start=pair * 2):
                assert entry.part == _recipe(doc, i)
                assert entry.source_id.value == expected_source
                assert entry.revision_id.value == expected_revision
                assert entry.evidence_id.value == ids[i]
                assert entry.source_role == "policy"
                assert entry.witness_id not in self.witnesses
                self.witnesses[entry.witness_id] = entry.evidence_id.value
                if isinstance(entry.part, dk.ParsedText) and entry.part.text.startswith("target"):
                    self.selected.append(entry.witness_id)
            next_cursor = page.next_cursor
            self.pages.append(
                (
                    None if cursor is None else _digest(cursor.value),
                    None if next_cursor is None else _digest(next_cursor.value),
                    [_digest(e.witness_id.value) for e in page.entries],
                )
            )
            if page_no == 1:
                assert cursor is not None
                self.replay = cursor
            if page_no < _CAPTURES * 4 - 1:
                assert page.status is dk.EvidencePageStatus.MORE
                assert next_cursor is not None
                assert next_cursor not in self.cursors
                self.cursors.add(next_cursor)
            else:
                assert page.status is dk.EvidencePageStatus.INCOMPLETE
                assert next_cursor is None
            cursor = next_cursor
            assert sum(ref() is not None for ref in self.parser.parts) <= _ITEMS * 2
        assert len(self.witnesses) == _ITEMS * _CAPTURES
        assert len(self.selected) * _ITEM == _CONTEXT.max_input_bytes


async def _record_roles(service: ReadEvidenceService, walk: _Observed) -> dict[str, object]:
    # The fee key identifies the row and supplies the source endpoint.
    table_id = walk.inventory[0][2][-1]
    token = next(t for t, value in walk.witnesses.items() if value == table_id)
    row = _recipe(0, 7)
    assert isinstance(row, dk.ParsedTable)
    roles = ("anchor", "source", "target")
    columns = (1, 1, 2)
    claims = tuple(
        WitnessClaim(
            witness_id=token,
            role=role,
            selector=CellClaim(row=1, column=column, value=row.rows[0][column - 1]),
        )
        for role, column in zip(roles, columns, strict=True)
    )
    offered = service.freeze(request="fees", attempt="fees-1", selected=frozenset({token}))
    result = b"fee mapping"
    sealed = await service.seal(offered=offered, claims=claims, result=result)
    record = SealEvidenceService.validate_captured(
        receipt=sealed.receipt,
        payload=sealed.payload,
        result=result,
        current=offered.context,
        authorized=True,
    )
    assert tuple(item.role for item in record.references) == roles
    assert tuple(item.column for item in record.references) == columns
    return {
        "witness": _digest(token.value),
        "roles": roles,
        "columns": columns,
        "row": 1,
        "closure": sealed.receipt.closure.value,
    }


async def _seal(
    service: ReadEvidenceService, walk: _Observed, reader: dk.EvidenceReader
) -> dict[str, object]:
    record_roles = await _record_roles(service, walk)
    selected = frozenset(walk.selected)
    first = service.freeze(request="extract", attempt="one", selected=selected)
    second = service.freeze(request="extract", attempt="two", selected=selected)
    other = service.freeze(request="review", attempt="three", selected=selected)
    assert first.issued == second.issued == other.issued
    claims = tuple(WitnessClaim(witness_id=t) for t in walk.selected)
    result = b"accepted selections"
    record = await service.seal(offered=second, claims=claims, result=result, final=True)
    before = service.usage
    with pytest.raises(dk.EvidenceReadError) as error:
        _ = await reader.page(cursor=walk.replay, byte_limit=_PAGE)
    assert error.value.reason is dk.EvidenceReadReason.INVOCATION_REVOKED
    recovered = SealEvidenceService.validate_captured(
        receipt=record.receipt,
        payload=record.payload,
        result=result,
        current=record.receipt.context,
        authorized=True,
    )
    assert recovered.issued == first.issued
    assert {w.witness_id: w.evidence_id.value for w in recovered.issued} == {
        t: walk.witnesses[t] for t in selected
    }
    assert service.usage == before
    assert walk.db.open == 0
    return {
        "closure": record.receipt.closure.value,
        "structure": record_roles,
        "context_bytes": _CONTEXT.max_input_bytes,
        "attempts": [(o.request, o.attempt) for o in (first, second, other)],
        "revoked": error.value.reason.value,
        "recovered": [_digest(w.witness_id.value) for w in recovered.issued],
        "final_usage": [before.reads, before.delivered_bytes, before.witnesses, before.captures],
    }


async def test_mixed_inventory(database_backend: DatabaseBackend, tmp_path: Path) -> None:
    config, adapters, parser, selections, denied, inventory = await ingest_inventory(
        database_backend, tmp_path
    )
    db = _Connections()
    walk = _Observed(inventory=inventory, db=db, parser=parser)
    async with (
        reading(
            backend=database_backend,
            config=config,
            integrations=adapters,
            selections=tuple(selections),
        ) as service,
        db.track(),
    ):
        manifest = service.manifest
        assert [(h.source_id.value, h.revision_id.value) for h in manifest.captures] == [
            (s, r) for s, r, _ in inventory
        ]
        reader = dk.EvidenceReader(service=service)
        with pytest.raises(dk.EvidenceReadError) as refusal:
            _ = await reader.page(capture_id=denied, byte_limit=_PAGE)
        assert refusal.value.reason is dk.EvidenceReadReason.CAPTURE_NOT_AUTHORIZED
        assert service.usage.reads == 0
        assert not parser.loads
        await walk.traverse(reader, manifest)
        assert service.buffer_peaks == (2, 262144)
        assert (
            service.usage.reads,
            service.usage.delivered_bytes,
            service.usage.captures,
            service.usage.witnesses,
        ) == (128, 4194304, 32, 256)
        assert service.manifest.limits.max_total_bytes == 5 * 1024 * 1024
        stats = {
            "invocation": manifest.invocation_id.value,
            "manifest": manifest.digest.value,
            "captures": [c.id.value for c in manifest.captures],
            "inventory": inventory,
            "pages": walk.pages,
            "witnesses": {_digest(t.value): v for t, v in walk.witnesses.items()},
            "selected": [_digest(t.value) for t in walk.selected],
            "connections": db.total,
            "peak": service.buffer_peaks,
            "loads": parser.loads.copy(),
            "denied": refusal.value.reason.value,
            "bytes": service.usage.delivered_bytes,
        }
        assert walk.replay is not None
        again = await reader.page(cursor=walk.replay, byte_limit=_PAGE)
        assert [_digest(e.witness_id.value) for e in again.entries] == walk.pages[1][2]
        assert parser.loads == [*range(_CAPTURES), 0]
        filtered = await reader.page(capture_id=manifest.captures[0].id, byte_limit=_PAGE)
        assert [_digest(e.witness_id.value) for e in filtered.entries] == walk.pages[0][2]
        assert service.usage.delivered_bytes == 4194304 + 2 * _PAGE
        assert db.open == 0
        (tmp_path / "inputs" / "guide-1.pdf").unlink()
        with pytest.raises(dk.EvidenceReadError) as failure:
            _ = await reader.page(capture_id=manifest.captures[1].id, byte_limit=_PAGE)
        assert failure.value.reason is dk.EvidenceReadReason.EVIDENCE_UNAVAILABLE
        assert db.open == 0
        assert service.usage.witnesses == _ITEMS * _CAPTURES
        sealed = await _seal(service, walk, reader)
    async with reading(
        backend=database_backend, config=config, integrations=adapters, selections=selections
    ) as fresh:
        assert manifest.invocation_id != fresh.manifest.invocation_id
        with pytest.raises(dk.EvidenceReadError) as foreign:
            _ = fresh.freeze(selected=frozenset(walk.selected))
        assert foreign.value.reason is dk.EvidenceReadReason.UNKNOWN_WITNESS
        sealed.update(
            {
                "fresh": fresh.manifest.invocation_id.value,
                "old_witness": foreign.value.reason.value,
                "missing": failure.value.reason.value,
            }
        )
    _ = (tmp_path / "inventory.json").write_text(
        json.dumps({**stats, **sealed}, sort_keys=True, indent=2) + "\n"
    )
