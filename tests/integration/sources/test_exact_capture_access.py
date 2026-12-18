"""Check pinned processing and normalized file correspondence with real persistence."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk
from domain_kernel._composition import source_runtime, transaction_resources
from domain_kernel._settings import load_settings
from domain_kernel.configuration import FilesystemReader, Retention
from domain_kernel.discovery.application.value_objects.capture_selection import CaptureSelection
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.sources.application.capture_access import UnverifiableCaptureError
from domain_kernel.sources.application.service import Sources
from tests.support.evidence_reader import reading

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


class _Parser:
    parser_id: str = "fixture"
    parser_version: str = "1"
    text: str = "Pin this output."
    calls: int = 0
    empty: bool = False

    def parse(
        self,
        *,
        content: dk.AcquiredSource,
        descriptor: dk.FileDescriptor,
        limits: dk.ProcessingLimits,
    ) -> Iterator[dk.ParsedText | dk.CoverageUnit]:
        assert content.byte_length <= limits.max_source_bytes
        assert isinstance(descriptor, dk.PDF)
        self.calls += 1
        if self.empty:
            yield dk.CoverageUnit(
                locator=dk.DocumentSpan(page=1, start=0, end=1), status=dk.CoverageStatus.EMPTY
            )
            return
        yield dk.ParsedText(text=self.text, locator=dk.DocumentSpan(page=1, start=0, end=16))


@pytest.mark.parametrize(
    "retention", [Retention(), Retention(extracted_text=True), Retention(evidence_excerpts=True)]
)
async def test_exact_capture_survives_later_processing(
    tmp_path: Path, retention: Retention
) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    _ = (inputs / "guide.pdf").write_bytes(b"%PDF-1.7\n% test\n%%EOF")
    config = dk.ClientConfiguration(
        base_dir=tmp_path,
        readers=[FilesystemReader(name="inputs", root="inputs")],
        retention=retention,
    )
    parser = _Parser()
    adapters = dk.ClientIntegrations(format_parsers={"pdf": parser})
    project = await dk.Client(config=config, integrations=adapters).create_project(
        actor="owner", name="rules"
    )
    first = await project.ingest_source(
        actor="owner", source=dk.PDF(path="guide.pdf", pages=[1]), name="guide"
    )
    second = await project.ingest_source_revision(
        actor="owner", source_id=first.source_id, source=dk.PDF(path="guide.pdf")
    )
    assert first.revision == second.revision
    assert first.processing_fingerprint != second.processing_fingerprint
    settings = load_settings(config=config)
    sources = Sources(
        project_id=project.id,
        resources=transaction_resources(settings=settings),
        runtime=source_runtime(settings=settings, integrations=adapters),
    )
    pin = await sources.pin_capture(inspected=first)
    with pytest.raises(dk.EvidenceUnavailableError):
        _ = await sources.pin_capture(inspected=replace(first, evidence=()))
    (entry,) = await sources.load_capture(pin=pin)
    assert entry.evidence == first.evidence[0]
    assert isinstance(entry.part, dk.ParsedText)
    assert entry.part.text == parser.text
    parser.text = "Altered passage."
    if retention.extracted_text or retention.evidence_excerpts:
        assert await sources.load_capture(pin=pin) == (entry,)
        assert parser.calls == len((first, second))
    else:
        with pytest.raises(dk.SourceRevisionMismatchError):
            _ = await sources.load_capture(pin=pin)
    legacy = replace(first, normalized_evidence_digest=None)
    encoded = RecordCodec.encode(value=legacy)
    assert b"normalized_evidence_digest" not in encoded
    assert RecordCodec.decode(content=encoded, expected=dk.IngestedSource) == legacy


@pytest.mark.parametrize("retained", [False, True])
async def test_pre_digest_ws1_outcome_is_preserved_and_never_guessed(
    tmp_path: Path, *, retained: bool
) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    _ = (inputs / "guide.pdf").write_bytes(b"%PDF-1.7\n% test\n%%EOF")
    config = dk.ClientConfiguration(
        base_dir=tmp_path,
        readers=[FilesystemReader(name="inputs", root="inputs")],
        retention=Retention(extracted_text=retained),
    )
    parser = _Parser()
    adapters = dk.ClientIntegrations(format_parsers={"pdf": parser})
    author = dk.Client(config=config, integrations=adapters)
    project = await author.create_project(actor="owner", name="rules")
    outcome = await project.ingest_source(
        actor="owner", name="one", source=dk.PDF(path="guide.pdf"), idempotency_key="record"
    )
    assert outcome.normalized_evidence_digest is not None
    legacy = replace(outcome, normalized_evidence_digest=None)
    wire = RecordCodec.encode(value=legacy)
    assert b"normalized_evidence_digest" not in wire
    db = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=db)) as conn, conn:
        assert (
            conn.execute(
                "UPDATE dk_source_ingestion SET data=? WHERE data=?",
                (wire, RecordCodec.encode(value=outcome)),
            ).rowcount
            == 1
        )
    other = dk.Client(config=config, integrations=adapters)
    assert (await other.inspect_database()).status == "ready"
    reopened = await other.get_project(name="rules")
    assert (
        await reopened.get_source_revision(
            source_id=legacy.source_id, revision_id=legacy.revision_id
        )
        == legacy.revision
    )
    assert (await reopened.list_source_revisions(source_id=legacy.source_id)).items == (
        legacy.revision,
    )
    assert (
        await reopened.ingest_source(
            actor="owner", name="one", source=dk.PDF(path="guide.pdf"), idempotency_key="record"
        )
        == legacy
    )
    settings = load_settings(config=config)
    sources = Sources(
        project_id=project.id,
        resources=transaction_resources(settings=settings),
        runtime=source_runtime(settings=settings, integrations=adapters),
    )
    pin = await sources.pin_capture(inspected=legacy)
    if retained:
        (entry,) = await sources.load_capture(pin=pin)
        assert entry.evidence == legacy.evidence[0]
    else:
        with pytest.raises(UnverifiableCaptureError):
            _ = await sources.load_capture(pin=pin)
    assert parser.calls == 1
    _ = await other.create_project(actor="owner", name="next")
    with closing(sqlite3.connect(database=db)) as conn:
        assert conn.execute("SELECT data FROM dk_source_ingestion").fetchone() == (wire,)


async def test_empty_coverage_is_distinct_from_unprocessed_input(
    database_backend: DatabaseBackend, tmp_path: Path
) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    _ = (inputs / "guide.pdf").write_bytes(b"%PDF-1.7\n% test\n%%EOF")
    config = database_backend.config.model_copy(
        update={"readers": [FilesystemReader(name="inputs", root="inputs")]}
    )
    first = await dk.Client(config=config).create_project(actor="owner", name="rules")
    original = await first.ingest_source(actor="owner", name="one", source=dk.PDF(path="guide.pdf"))
    parser = _Parser()
    parser.empty = True
    adapters = dk.ClientIntegrations(format_parsers={"pdf": parser})
    second = await dk.Client(config=config, integrations=adapters).get_project(name="rules")
    verified = await second.ingest_source_revision(
        actor="owner", source_id=original.source_id, source=dk.PDF(path="guide.pdf")
    )
    assert verified.revision == original.revision
    async with reading(
        backend=database_backend,
        config=config,
        integrations=adapters,
        selections=(CaptureSelection(inspected=original), CaptureSelection(inspected=verified)),
    ) as service:
        reader = dk.EvidenceReader(service=service)
        unknown, empty = service.manifest.captures
        one = await reader.page(capture_id=unknown.id, byte_limit=1)
        two = await reader.page(capture_id=empty.id, byte_limit=1)
        assert one.status is dk.EvidencePageStatus.INCOMPLETE
        assert two.status is dk.EvidencePageStatus.COMPLETE
        assert one.entries == two.entries == ()
        assert one.next_cursor is two.next_cursor is None
        assert (service.usage.reads, service.usage.witnesses, service.usage.delivered_bytes) == (
            2,
            0,
            0,
        )
