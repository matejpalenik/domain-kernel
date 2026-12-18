"""Validate original SDK evidence receipts independently of live strategy access."""

from __future__ import annotations

import asyncio
import sys
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk
from domain_kernel.discovery.application.services.seal_evidence_service import SealEvidenceService
from domain_kernel.discovery.application.value_objects.capture_selection import CaptureSelection
from domain_kernel.discovery.application.value_objects.cell_claim import CellClaim
from domain_kernel.discovery.application.value_objects.text_claim import TextClaim
from domain_kernel.discovery.application.value_objects.witness_claim import WitnessClaim
from domain_kernel.discovery.domain.value_objects.evidence_receipt import EvidenceReceipt
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing
from tests.support.evidence_reader import client, ingest, prose, reading

if TYPE_CHECKING:
    from pathlib import Path

    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def test_original_closure_survives_revocation(database_backend: DatabaseBackend) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    capture = await ingest(project=project, name="one", parts=prose("Český text", "other"))
    selections = (CaptureSelection(inspected=capture, role="reference"),)
    result = b"controlled-response"
    async with reading(backend=database_backend, selections=selections) as service:
        reader = dk.EvidenceReader(service=service)
        page = await reader.page(byte_limit=12)
        token = page.entries[0].witness_id
        claim = WitnessClaim(witness_id=token, selector=TextClaim(start=0, end=5, quote="Český"))
        first = service.freeze(request="extract", attempt="first")
        retry = service.freeze(request="extract", attempt="retry")
        review = service.freeze(request="review", attempt="third")
        assert first.issued == retry.issued == review.issued
        next_page = await reader.page(cursor=page.next_cursor, byte_limit=12)
        for invalid in (
            replace(claim, witness_id=dk.IssuedWitnessId("fabricated")),
            replace(claim, witness_id=next_page.entries[0].witness_id),
            replace(claim, selector=TextClaim(start=0, end=99, quote="Český")),
            replace(claim, selector=TextClaim(start=0, end=5, quote="ČESKÝ")),
            replace(claim, selector=TextClaim(start=-1, end=2, quote="Če")),
            replace(claim, selector=TextClaim(start=3, end=3, quote="")),
        ):
            with pytest.raises(dk.EvidenceReadError):
                _ = await service.seal(offered=retry, claims=(invalid,), result=result)
        record = await service.seal(offered=retry, claims=(claim,), result=result)
        assert b"other" not in record.payload
        assert "Český".encode() not in record.payload
        assert record.receipt.attempt == "retry"
        assert record.receipt.invocation_id == service.manifest.invocation_id
    before = service.usage
    with pytest.raises(dk.EvidenceReadError):
        _ = await reader.page(cursor=page.next_cursor, byte_limit=12)
    restored = SealEvidenceService.validate_captured(
        receipt=record.receipt,
        payload=record.payload,
        result=result,
        current=record.receipt.context,
        authorized=True,
    )
    assert restored.issued == first.issued
    assert restored.issued[0].evidence_id == capture.evidence[0].id
    assert restored.issued[0].source_role == "reference"
    assert restored.references[0].digest == Hashing.hash_bytes(content="Český".encode())
    assert service.usage == before
    changed = replace(record.receipt.context, pins=Hashing.hash_bytes(content=b"new pins"))
    for data, body, context, permitted in (
        (None, result, record.receipt.context, True),
        (record.payload + b" ", result, record.receipt.context, True),
        (record.payload, b"changed response", record.receipt.context, True),
        (record.payload, result, changed, True),
        (record.payload, result, record.receipt.context, False),
    ):
        with pytest.raises(dk.EvidenceReadError):
            _ = SealEvidenceService.validate_captured(
                receipt=record.receipt,
                payload=data,
                result=body,
                current=context,
                authorized=permitted,
            )
    async with reading(backend=database_backend, selections=selections) as fresh:
        _ = await dk.EvidenceReader(service=fresh).page(byte_limit=12)
        with pytest.raises(dk.EvidenceReadError):
            _ = await fresh.seal(offered=retry, claims=(claim,), result=result)
        with pytest.raises(dk.EvidenceReadError):
            _ = await fresh.seal(offered=fresh.freeze(), claims=(claim,), result=result)


async def test_typed_cells_and_record_roles(database_backend: DatabaseBackend) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    table = dk.ParsedTable(
        name="rules",
        columns=("ID", "source", "target"),
        rows=((1, "A", "B"), (2, "A", "C")),
        locator=dk.CellRange(sheet="rates", cells="A1:C3"),
    )
    capture = await ingest(project=project, name="table", parts=(table,))
    async with reading(
        backend=database_backend, selections=(CaptureSelection(inspected=capture),)
    ) as service:
        page = await dk.EvidenceReader(service=service).page(byte_limit=2048)
        entry = page.entries[0]
        assert entry.part == table
        offered = service.freeze()
        claims = tuple(
            WitnessClaim(
                witness_id=entry.witness_id,
                role=role,
                selector=CellClaim(row=1, column=index, value=value),
            )
            for index, (role, value) in enumerate(
                (("anchor", 1), ("source", "A"), ("target", "B")), start=1
            )
        )
        for invalid in (
            CellClaim(row=0, column=1, value=1),
            CellClaim(row=1, column=1, value=True),
            CellClaim(row=1, column=1, value="1"),
            CellClaim(row=2, column=1, value=2),
        ):
            with pytest.raises(dk.EvidenceReadError):
                _ = await service.seal(
                    offered=offered,
                    claims=(replace(claims[0], selector=invalid), *claims[1:]),
                    result=b"table",
                )
        record = await service.seal(offered=offered, claims=claims, result=b"table", final=True)
        with pytest.raises(dk.EvidenceReadError):
            _ = service.freeze()
    restored = SealEvidenceService.validate_captured(
        receipt=record.receipt,
        payload=record.payload,
        result=b"table",
        current=record.receipt.context,
        authorized=True,
    )
    assert [ref.role for ref in restored.references] == ["anchor", "source", "target"]
    assert len(restored.issued) == 1


async def test_prose_scope_and_role_order_survive_only_on_the_original_witness(
    database_backend: DatabaseBackend,
) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    text = "# Terms\nSupplier\nBuyer\n# Terms\nBuyer"
    capture = await ingest(project=project, name="terms", parts=prose(text, text))
    async with reading(
        backend=database_backend, selections=(CaptureSelection(inspected=capture),)
    ) as service:
        page = await dk.EvidenceReader(service=service).page(byte_limit=256)
        a, b = page.entries
        claims = tuple(
            WitnessClaim(
                witness_id=a.witness_id,
                role=role,
                selector=TextClaim(start=start, end=end, quote=text[start:end]),
            )
            for role, start, end in (("anchor", 0, 7), ("source", 8, 16), ("target", 17, 22))
        )
        offer = service.freeze()
        for target in (
            replace(claims[2], selector=TextClaim(start=31, end=36, quote="Buyer")),
            replace(claims[2], witness_id=b.witness_id),
            replace(claims[2], role="anchor"),
        ):
            with pytest.raises(dk.EvidenceReadError) as error:
                _ = await service.seal(offered=offer, claims=(*claims[:2], target), result=b"terms")
            assert error.value.reason is dk.EvidenceReadReason.INVALID_RANGE
        record = await service.seal(offered=offer, claims=claims, result=b"terms", final=True)
    closure = SealEvidenceService.validate_captured(
        receipt=record.receipt,
        payload=record.payload,
        result=b"terms",
        current=offer.context,
        authorized=True,
    )
    assert [(r.start, r.end, r.role) for r in closure.references] == [
        (0, 7, "anchor"),
        (8, 16, "source"),
        (17, 22, "target"),
    ]
    assert [w.witness_id for w in closure.issued] == [a.witness_id]


async def test_original_receipt_reopens_without_a_reader(
    database_backend: DatabaseBackend, tmp_path: Path
) -> None:
    project = await client(backend=database_backend).create_project(actor="owner", name="rules")
    capture = await ingest(project=project, name="one", parts=prose("first", "second"))
    async with reading(
        backend=database_backend, selections=(CaptureSelection(inspected=capture),)
    ) as service:
        page = await dk.EvidenceReader(service=service).page(byte_limit=5)
        entry = page.entries[0]
        record = await service.seal(
            offered=service.freeze(request="extract", attempt="one"),
            claims=(WitnessClaim(witness_id=entry.witness_id),),
            result=b"captured",
            final=True,
        )
    receipt = record.receipt
    assert page.next_cursor is not None
    assert page.next_cursor.value.encode() not in record.payload
    assert b"first" not in record.payload
    for altered in (
        replace(receipt, request="other"),
        replace(receipt, attempt="two"),
        replace(receipt, invocation_id=dk.StrategyInvocationId("other")),
        replace(receipt, manifest=Hashing.hash_bytes(content=b"other")),
    ):
        with pytest.raises(dk.EvidenceReadError):
            _ = SealEvidenceService.validate_captured(
                receipt=altered,
                payload=record.payload,
                result=b"captured",
                current=receipt.context,
                authorized=True,
            )
    _ = (tmp_path / "parent").write_bytes(
        RecordCodec.encode(value=receipt, root_type=EvidenceReceipt)
    )
    _ = (tmp_path / "closure").write_bytes(record.payload)
    _ = (tmp_path / "current").write_bytes(RecordCodec.encode(value=receipt.context))
    script = """
from pathlib import Path
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.discovery.domain.value_objects.evidence_context import EvidenceContext
from domain_kernel.discovery.domain.value_objects.evidence_receipt import EvidenceReceipt
from domain_kernel.discovery.application.services.seal_evidence_service import SealEvidenceService
receipt=RecordCodec.decode(content=Path("parent").read_bytes(),expected=EvidenceReceipt,root_type=EvidenceReceipt)
current=RecordCodec.decode(content=Path("current").read_bytes(),expected=EvidenceContext)
verified=SealEvidenceService.validate_captured(receipt=receipt,payload=Path("closure").read_bytes(),result=b"captured",current=current,authorized=True)
print(verified.issued[0].evidence_id.value)
"""
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-I", "-c", script, cwd=tmp_path, stdout=asyncio.subprocess.PIPE
    )
    stdout, _ = await process.communicate()
    assert process.returncode == 0
    assert stdout.decode().strip() == capture.evidence[0].id.value
