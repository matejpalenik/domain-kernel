"""Check the restricted public evidence surface independently of a strategy."""

from __future__ import annotations

import inspect
from dataclasses import replace

import pytest

import domain_kernel as dk
from tests.support.evidence_reader import LIMITS, text_entry


def test_only_public_access_is_a_keyword_only_async_page() -> None:
    assert {name for name in vars(dk.EvidenceReader) if not name.startswith("_")} == {"page"}
    assert inspect.iscoroutinefunction(dk.EvidenceReader.page)
    arguments = inspect.signature(dk.EvidenceReader.page).parameters
    assert tuple(arguments) == ("self", "cursor", "capture_id", "byte_limit")
    for name in ("cursor", "capture_id", "byte_limit"):
        assert arguments[name].kind == inspect.Parameter.KEYWORD_ONLY
    with pytest.raises(TypeError):
        _ = inspect.signature(dk.EvidenceReader.page).bind(object())


@pytest.mark.parametrize("size", [0, -1, True])
def test_limits_are_positive_exact_integers(size: int) -> None:
    with pytest.raises((ValueError, TypeError)):
        _ = dk.EvidenceReadLimits(
            max_page_bytes=size,
            max_total_bytes=12,
            max_page_reads=1,
            max_distinct_captures=1,
            max_issued_witnesses=2,
            max_elapsed_seconds=5.0,
            max_concurrent_reads=1,
        )


def test_public_records_reject_untyped_or_contradictory_values() -> None:
    from_test = text_entry(text="one", position=1)
    evidence = from_test.evidence
    capture = dk.EvidenceCapture(
        id=dk.EvidenceCaptureId("capture"),
        source_id=evidence.source.source_id,
        revision_id=evidence.source.revision_id,
        processing_fingerprint="fixture",
        source_role="policy",
        coverage=(),
        evidence_count=1,
    )
    manifest = dk.EvidenceManifest(
        run_id=dk.DiscoveryRunId("run"),
        invocation_id=dk.StrategyInvocationId("invocation"),
        digest=dk.ContentHash("sha256:" + "0" * 64),
        captures=(capture,),
        limits=LIMITS,
    )
    entry = dk.EvidenceEntry(
        witness_id=dk.IssuedWitnessId("witness"),
        capture_id=capture.id,
        source_id=capture.source_id,
        revision_id=capture.revision_id,
        evidence_id=evidence.id,
        source_role="policy",
        part=from_test.part,
    )
    page = dk.EvidencePage(
        capture_id=capture.id,
        entries=(entry,),
        consumed_bytes=3,
        coverage=(),
        next_cursor=None,
        status=dk.EvidencePageStatus.COMPLETE,
    )
    with pytest.raises(TypeError):
        _ = replace(entry, part="uncaptured")
    with pytest.raises(TypeError):
        _ = replace(manifest, invocation_id=manifest.run_id)
    with pytest.raises(TypeError):
        _ = replace(capture, id=entry.witness_id)
    with pytest.raises(TypeError):
        _ = replace(page, status="complete")
    with pytest.raises(ValueError, match="cursor"):
        _ = replace(page, next_cursor=dk.EvidenceCursor("bad"))
    with pytest.raises(ValueError, match="witness"):
        _ = replace(page, entries=(entry, entry))
    with pytest.raises(ValueError, match="bytes"):
        _ = replace(page, consumed_bytes=0)
