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
from domain_kernel.configuration import FilesystemReader, InMemoryProcessing, Retention
from domain_kernel.discovery.application.value_objects.capture_selection import CaptureSelection
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.application.idempotency.lease import Lease
from domain_kernel.shared.application.idempotency.operation_outcome import OperationOutcome
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.sources.application.capture_access import CaptureRepository
from domain_kernel.sources.application.evidence_integrity import evidence_digest
from domain_kernel.sources.application.service import Sources
from tests.support.evidence_reader import OfflineResolver, ingest, prose, reading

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
    ) -> Iterator[dk.ParsedText | dk.ParsedTable | dk.CoverageUnit]:
        assert content.byte_length <= limits.max_source_bytes
        self.calls += 1
        if isinstance(descriptor, dk.CSV):
            yield dk.ParsedTable(
                name="names",
                columns=("ID",),
                rows=(("a",), ("é",)),
                locator=dk.CellRange(sheet="csv", cells="A1:A3"),
                row_locators=tuple(dk.CellRange(sheet="csv", cells=cell) for cell in ("A2", "A3")),
            )
            return
        assert isinstance(descriptor, dk.PDF)
        if self.empty:
            yield dk.CoverageUnit(
                locator=dk.DocumentSpan(page=1, start=0, end=1), status=dk.CoverageStatus.EMPTY
            )
            return
        yield dk.ParsedText(
            text=self.text, locator=dk.DocumentSpan(page=1, start=0, end=len(self.text))
        )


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
    with pytest.raises(ValueError, match="digest"):
        _ = replace(first, normalized_evidence_digest=None)


@pytest.mark.parametrize(
    "retention", [Retention(extracted_text=True), Retention(evidence_excerpts=True)]
)
async def test_later_retention_cannot_supply_a_different_processing(
    tmp_path: Path, retention: Retention
) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    _ = (inputs / "guide.pdf").write_bytes(b"%PDF-1.7\n% test\n%%EOF")
    config = dk.ClientConfiguration(
        base_dir=tmp_path,
        readers=[FilesystemReader(name="inputs", root="inputs")],
    )
    parser = _Parser()
    adapters = dk.ClientIntegrations(format_parsers={"pdf": parser})
    author = dk.Client(config=config, integrations=adapters)
    project = await author.create_project(actor="owner", name="rules")
    outcome = await project.ingest_source(
        actor="owner", name="one", source=dk.PDF(path="guide.pdf"), idempotency_key="record"
    )
    assert outcome.normalized_evidence_digest is not None
    parser.text = "Altered passage."
    other = dk.Client(
        config=config.model_copy(update={"retention": retention}), integrations=adapters
    )
    reopened = await other.get_project(name="rules")
    later = await reopened.ingest_source_revision(
        actor="owner", source_id=outcome.source_id, source=dk.PDF(path="guide.pdf")
    )
    assert later.evidence == outcome.evidence
    assert later.normalized_evidence_digest != outcome.normalized_evidence_digest
    settings = load_settings(config=config)
    sources = Sources(
        project_id=project.id,
        resources=transaction_resources(settings=settings),
        runtime=source_runtime(settings=settings, integrations=adapters),
    )
    pin = await sources.pin_capture(inspected=outcome)
    with pytest.raises(dk.SourceRevisionMismatchError):
        _ = await sources.load_capture(pin=pin)
    (current,) = await sources.load_capture(pin=await sources.pin_capture(inspected=later))
    assert isinstance(current.part, dk.ParsedText)
    assert current.part.text == parser.text

    encoded = RecordCodec.encode(value=outcome)
    digest = CanonicalJson.encode(
        value=RecordCodec.to_value(value=outcome.normalized_evidence_digest)
    )
    wire = encoded.replace(b'"normalized_evidence_digest":' + digest + b",", b"")
    assert b"normalized_evidence_digest" not in wire
    db = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=db)) as conn, conn:
        assert (
            conn.execute(
                "UPDATE dk_source_ingestion SET data=? WHERE data=?",
                (wire, encoded),
            ).rowcount
            == 1
        )
    inspection = await other.inspect_database()
    assert inspection.status == "incompatible"
    assert inspection.record_family == "source_ingestion"
    with pytest.raises(dk.DatabaseCompatibilityError):
        _ = await reopened.ingest_source(
            actor="owner", name="one", source=dk.PDF(path="guide.pdf"), idempotency_key="record"
        )
    assert parser.calls == len((outcome, later))
    with closing(sqlite3.connect(database=db)) as conn:
        assert conn.execute(
            "SELECT data FROM dk_source_ingestion WHERE data=?", (wire,)
        ).fetchone() == (wire,)


async def _read_at_expansion_limit(
    *,
    backend: DatabaseBackend,
    config: dk.ClientConfiguration,
    capture: dk.IngestedSource,
    integrations: dk.ClientIntegrations | None = None,
) -> dk.EvidencePage:
    """Deliver the complete capture at the exact limit and reject it one byte below."""
    selections = (CaptureSelection(inspected=capture),)
    async with reading(
        backend=backend, config=config, selections=selections, integrations=integrations
    ) as service:
        page = await dk.EvidenceReader(service=service).page(byte_limit=2048)
        assert page.status is dk.EvidencePageStatus.COMPLETE
        assert service.usage.delivered_bytes == page.consumed_bytes

    size = config.processing.max_expanded_bytes
    smaller = config.model_copy(
        update={"processing": InMemoryProcessing(max_expanded_bytes=size - 1)}
    )
    async with reading(
        backend=backend, config=smaller, selections=selections, integrations=integrations
    ) as service:
        with pytest.raises(dk.EvidenceReadError) as error:
            _ = await dk.EvidenceReader(service=service).page(byte_limit=2048)
        assert error.value.reason is dk.EvidenceReadReason.MATERIALIZATION_LIMIT
        assert service.usage.witnesses == 0
    return page


@pytest.mark.parametrize(
    "retention", [Retention(extracted_text=True), Retention(evidence_excerpts=True)]
)
async def test_file_limits_count_normalized_bytes_without_storage_metadata(
    database_backend: DatabaseBackend, tmp_path: Path, retention: Retention
) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    path = inputs / "guide.pdf"
    _ = path.write_bytes(b"%PDF-1.7\n% test\n%%EOF")
    parser = _Parser()
    parser.text = "café"
    size = len(parser.text.encode())
    adapters = dk.ClientIntegrations(format_parsers={"pdf": parser})
    config = database_backend.config.model_copy(
        update={
            "readers": [FilesystemReader(name="inputs", root="inputs")],
            "retention": retention,
            "processing": InMemoryProcessing(max_expanded_bytes=size),
        }
    )
    project = await dk.Client(config=config, integrations=adapters).create_project(
        actor="owner", name="rules"
    )
    capture = await project.ingest_source(
        actor="owner", name="one", source=dk.PDF(path="guide.pdf")
    )
    path.unlink()
    page = await _read_at_expansion_limit(backend=database_backend, config=config, capture=capture)
    assert page.entries[0].part == dk.ParsedText(
        text=parser.text, locator=capture.evidence[0].locator
    )
    assert page.consumed_bytes == size

    factory = database_backend.factory()
    async with factory() as transaction, transaction.begin(read_only=True):
        repository = transaction.sources
        assert isinstance(repository, CaptureRepository)
        pin = await repository.pin_capture(inspected=capture)
        with pytest.raises(dk.ResourceLimitError):
            _ = await repository.capture_records(pin=pin, limit=size)


@pytest.mark.parametrize(
    "retention", [Retention(), Retention(extracted_text=True), Retention(evidence_excerpts=True)]
)
async def test_reparsed_and_retained_rows_share_one_header_and_one_expansion_budget(
    database_backend: DatabaseBackend, tmp_path: Path, retention: Retention
) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    _ = (inputs / "names.csv").write_text("ID\na\né\n")
    size = len("IDaé".encode())
    adapters = dk.ClientIntegrations(format_parsers={"csv": _Parser()})
    config = database_backend.config.model_copy(
        update={
            "readers": [FilesystemReader(name="inputs", root="inputs")],
            "retention": retention,
            "processing": InMemoryProcessing(max_expanded_bytes=size),
        }
    )
    project = await dk.Client(config=config, integrations=adapters).create_project(
        actor="owner", name="rules"
    )
    capture = await project.ingest_source(
        actor="owner", name="names", source=dk.CSV(path="names.csv")
    )
    page = await _read_at_expansion_limit(
        backend=database_backend, config=config, capture=capture, integrations=adapters
    )
    assert [entry.evidence_id for entry in page.entries] == [item.id for item in capture.evidence]
    assert page.consumed_bytes > size


@pytest.mark.parametrize(
    "retention", [Retention(extracted_text=True), Retention(evidence_excerpts=True)]
)
async def test_host_limits_use_the_canonical_capture_size(
    database_backend: DatabaseBackend, retention: Retention
) -> None:
    config = database_backend.config.model_copy(update={"retention": retention})
    adapters = dk.ClientIntegrations(
        parsed_source_providers=[dk.ParsedSourceProvider(name="test", resolver=OfflineResolver())]
    )
    project = await dk.Client(config=config, integrations=adapters).create_project(
        actor="owner", name="rules"
    )
    capture = await ingest(project=project, name="one", parts=prose("hello"))
    size = capture.revision.byte_length
    exact = config.model_copy(update={"processing": InMemoryProcessing(max_expanded_bytes=size)})
    page = await _read_at_expansion_limit(
        backend=database_backend, config=exact, capture=capture, integrations=adapters
    )
    assert page.entries[0].part == prose("hello")[0]


async def test_statement_limit_counts_text_without_the_attribution_envelope(
    database_backend: DatabaseBackend,
) -> None:
    config = database_backend.config.model_copy(
        update={"processing": InMemoryProcessing(max_expanded_bytes=5)}
    )
    project = await dk.Client(config=config).create_project(actor="owner", name="rules")
    statement = dk.Statement(
        text="café",
        speaker=dk.Person(id=dk.PersonId("author"), name="Ari", role="Owner"),
        context="Meeting notes",
        form=dk.StatementForm.QUOTATION,
        intent=dk.StatementIntent.ASSERTION,
    )
    capture = await project.ingest_source(actor="owner", name="one", source=statement)
    page = await _read_at_expansion_limit(backend=database_backend, config=config, capture=capture)
    assert page.consumed_bytes == len(statement.text.encode())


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


async def test_empty_inventory_cannot_expose_substituted_coverage(
    database_backend: DatabaseBackend, tmp_path: Path
) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    _ = (inputs / "guide.pdf").write_bytes(b"%PDF-1.7\n% test\n%%EOF")
    config = database_backend.config.model_copy(
        update={"readers": [FilesystemReader(name="inputs", root="inputs")]}
    )
    parser = _Parser()
    parser.empty = True
    adapters = dk.ClientIntegrations(format_parsers={"pdf": parser})
    project = await dk.Client(config=config, integrations=adapters).create_project(
        actor="owner", name="rules"
    )
    empty = await project.ingest_source(actor="owner", name="one", source=dk.PDF(path="guide.pdf"))
    factory = database_backend.factory()
    async with factory() as tx, tx.begin():
        profile = await tx.sources.profile(revision=empty.revision)
        assert profile is not None
        (unit,) = profile.coverage
        unreadable = replace(
            profile, coverage=(replace(unit, status=dk.CoverageStatus.UNREADABLE),)
        )
        inspected = replace(
            empty, normalized_evidence_digest=evidence_digest(profile=unreadable, excerpts=())
        )
        assert inspected != empty
        # Give the second receipt its own durable operation. The only mismatch
        # under test is the digest of the evidence behind that receipt.
        operation = Invocation.resolve(
            project_id=project.id,
            model_id=None,
            actor="owner",
            operation="ingest_source_revision",
            key="substituted",
            intent="unreadable",
        )
        lease = await tx.operations.claim(invocation=operation, owner="worker")
        assert isinstance(lease, Lease)
        # A storage mix-up pairs the unreadable receipt with the valid empty profile.
        await tx.sources.add_result(
            project_id=project.id, key="substituted", result=inspected, profile=profile
        )
        await tx.operations.complete(
            invocation=operation,
            lease=lease,
            outcome=OperationOutcome(resource_kind="source_ingestion", resource_id="substituted"),
        )

    with pytest.raises(dk.EvidenceReadError) as error:
        async with reading(
            backend=database_backend,
            config=config,
            selections=(CaptureSelection(inspected=inspected),),
        ):
            pytest.fail("The manifest must not expose unverified coverage.")
    assert error.value.reason is dk.EvidenceReadReason.CAPTURE_NOT_AUTHORIZED


@pytest.mark.parametrize("column", ["data", "profile_data", "missing", "parser", "swap"])
async def test_ingestion_receipt_and_profile_require_the_same_processing(
    tmp_path: Path, column: str
) -> None:
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    _ = (inputs / "guide.pdf").write_bytes(b"%PDF-1.7\n% test\n%%EOF")
    config = dk.ClientConfiguration(
        base_dir=tmp_path, readers=[FilesystemReader(name="inputs", root="inputs")]
    )
    adapters = dk.ClientIntegrations(format_parsers={"pdf": _Parser()})
    writer = dk.Client(config=config, integrations=adapters)
    project = await writer.create_project(actor="owner", name="rules")
    source = dk.PDF(path="guide.pdf", pages=[1])
    first = await project.ingest_source(
        actor="owner", source=source, name="guide", idempotency_key="first"
    )
    second = await project.ingest_source_revision(
        actor="owner",
        source_id=first.source_id,
        source=dk.PDF(path="guide.pdf"),
        idempotency_key="second",
    )
    assert first.revision == second.revision
    assert first.processing_fingerprint != second.processing_fingerprint
    profile = await project.profile_source(
        actor="owner", revision=first.revision, processing_fingerprint=first.processing_fingerprint
    )
    _ = await writer.create_project(actor="owner", name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        updates = {
            "data": """UPDATE dk_source_ingestion SET data=(
                SELECT data FROM dk_source_ingestion ORDER BY recorded_at DESC LIMIT 1)
                WHERE recorded_at=(SELECT min(recorded_at) FROM dk_source_ingestion)""",
            "profile_data": """UPDATE dk_source_ingestion SET profile_data=(
                SELECT profile_data FROM dk_source_ingestion ORDER BY recorded_at DESC LIMIT 1)
                WHERE recorded_at=(SELECT min(recorded_at) FROM dk_source_ingestion)""",
        }
        if column in updates:
            assert conn.execute(updates[column]).rowcount == 1
        elif column == "swap":
            receipts: list[tuple[str, bytes, bytes]] = conn.execute(
                "SELECT identity, data, profile_data FROM dk_source_ingestion"
            ).fetchall()
            assert {receipt for _, receipt, _ in receipts} == {
                RecordCodec.encode(value=first),
                RecordCodec.encode(value=second),
            }
            for (identifier, _, _), (_, data, metadata) in zip(
                receipts, reversed(receipts), strict=True
            ):
                assert (
                    conn.execute(
                        "UPDATE dk_source_ingestion SET data=?, profile_data=? WHERE identity=?",
                        (data, metadata, identifier),
                    ).rowcount
                    == 1
                )
        else:
            changed = replace(
                profile, processing=replace(profile.processing, parser_id="unrelated")
            )
            assert (
                conn.execute(
                    """UPDATE dk_source_ingestion SET profile_data=?
                   WHERE recorded_at=(SELECT min(recorded_at) FROM dk_source_ingestion)""",
                    (None if column == "missing" else RecordCodec.encode(value=changed),),
                ).rowcount
                == 1
            )
    before = path.read_bytes()
    for reader in (writer, dk.Client(config=config, integrations=adapters)):
        target = await reader.get_project(name="rules")
        if column == "swap":
            # Both rows are internally valid. The request supplies the page selection.
            with pytest.raises(dk.IdempotencyConflictError):
                _ = await target.ingest_source(
                    actor="owner", source=source, name="guide", idempotency_key="first"
                )
            assert path.read_bytes() == before
            continue
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await target.ingest_source(
                actor="owner", source=source, name="guide", idempotency_key="first"
            )
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await target.profile_source(
                actor="owner",
                revision=first.revision,
                processing_fingerprint=first.processing_fingerprint,
            )
        family = "source_ingestion" if column == "missing" else "source_profile"
        assert (await reader.inspect_database()).record_family == family
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await reader.create_project(actor="owner", name="forbidden")
        assert path.read_bytes() == before
