"""Check spreadsheet commitments independently of the excerpt retention policy."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.sources.application import capture_access
from domain_kernel.sources.application.capture_access import CaptureRecords, verify_file
from domain_kernel.sources.application.evidence_integrity import evidence_digest
from domain_kernel.sources.application.file_parsing import FileParsing
from domain_kernel.sources.application.parsed_sources import capture_excerpts

if TYPE_CHECKING:
    from domain_kernel.shared.json_value import JsonValue
    from domain_kernel.sources.domain.models import RetainedExcerpt


def _spreadsheet() -> tuple[dk.SourceProfile, tuple[RetainedExcerpt, ...]]:
    source = dk.SourceRevision(
        project_id=dk.ProjectId("p"),
        source_id=dk.SourceId("s"),
        revision_id=dk.SourceRevisionId("sha256:" + "0" * 64),
        byte_length=32,
        origin=dk.FileOrigin(
            reader="files",
            provider_scope="local",
            location="fees.csv",
            provider_version=None,
            acquired_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
    )
    table = dk.ParsedTable(
        name="fees",
        columns=("Fee" * 4096,),
        rows=((1,), (2,), (3,)),
        locator=dk.CellRange(sheet="rates", cells="A1:A4"),
        row_locators=tuple(dk.CellRange(sheet="rates", cells=f"A{i}") for i in range(2, 5)),
    )
    parsed = FileParsing(pages=None, sections=(), tables=(table,), texts=(), coverage=())
    profile, evidence = parsed.capture(
        processing=dk.ProcessingRecord(
            source=source, fingerprint="rates", parser_id="test", parser_version="1"
        ),
        descriptor=dk.CSV(path="fees.csv"),
    )
    return profile, capture_excerpts(evidence=evidence, parts=(table,))


def test_digest_serializes_a_spreadsheet_header_once(monkeypatch: pytest.MonkeyPatch) -> None:
    profile, excerpts = _spreadsheet()
    header = profile.tables[0].columns[0].name.encode()
    encode = CanonicalJson.encode
    copies = 0

    def observe(*, value: JsonValue) -> bytes:
        nonlocal copies
        encoded = encode(value=value)
        copies += encoded.count(header)
        return encoded

    monkeypatch.setattr(CanonicalJson, "encode", staticmethod(observe))
    digest = evidence_digest(profile=profile, excerpts=iter(excerpts))
    assert copies == 1
    records = _records(profile=profile, excerpts=excerpts, digest=digest)
    copies = 0
    assert verify_file(records=records, excerpts=excerpts) == excerpts
    assert copies == 1


def test_digest_binds_header_coordinates_and_typed_values_for_each_row() -> None:
    profile, excerpts = _spreadsheet()
    expected = evidence_digest(profile=profile, excerpts=excerpts)
    first, middle, last = excerpts
    row = middle.part
    assert isinstance(row, dk.ParsedTable)
    for changed in (
        replace(row, name="other"),
        replace(row, columns=("Other",)),
        replace(row, rows=((2.0,),)),
        replace(row, locator=dk.CellRange(sheet="rates", cells="B3")),
    ):
        citation = replace(middle.evidence, locator=changed.locator)
        replacement = replace(middle, evidence=citation, part=changed)
        assert evidence_digest(profile=profile, excerpts=(first, replacement, last)) != expected
    assert evidence_digest(profile=profile, excerpts=reversed(excerpts)) != expected


def _records(
    *, profile: dk.SourceProfile, excerpts: tuple[RetainedExcerpt, ...], digest: dk.ContentHash
) -> CaptureRecords:
    result = dk.IngestedSource(
        revision=profile.source,
        processing_fingerprint=profile.processing.fingerprint,
        normalized_evidence_digest=digest,
        evidence=tuple(item.evidence for item in excerpts),
    )
    return CaptureRecords(result=result, profile=profile, cached=None)


def test_previous_spreadsheet_digest_requires_an_exact_bounded_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile, excerpts = _spreadsheet()
    # Captured with the original full-row encoder at b8bf094.
    previous = dk.ContentHash(
        "sha256:bf64b63cf505517693259a0557c8100158a82cfae33324ac8e7aba3f5df96998"
    )
    records = _records(profile=profile, excerpts=excerpts, digest=previous)
    assert verify_file(records=records, excerpts=excerpts) == excerpts
    first, middle, last = excerpts
    assert isinstance(middle.part, dk.ParsedTable)
    changed = replace(middle, part=replace(middle.part, rows=((2.0,),)))
    with pytest.raises(dk.SourceRevisionMismatchError):
        _ = verify_file(records=records, excerpts=(first, changed, last))

    monkeypatch.setattr(
        capture_access, "MAX_RETAINED_BYTES", 2 * len(profile.tables[0].columns[0].name)
    )
    with pytest.raises(dk.ResourceLimitError):
        _ = verify_file(records=records, excerpts=excerpts)
