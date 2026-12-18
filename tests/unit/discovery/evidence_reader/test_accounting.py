"""Check deterministic replay and serialized competing issuance against fixed totals."""

from __future__ import annotations

from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

import domain_kernel as dk
from domain_kernel.discovery.application.policies.evidence.page_policy import PagePolicy
from domain_kernel.discovery.application.state.evidence_ledger import EvidenceLedger
from tests.support.evidence_reader import LIMITS, text_entry


def _ledger(*, limits: dk.EvidenceReadLimits = LIMITS) -> EvidenceLedger:
    header = dk.EvidenceCapture(
        id=dk.EvidenceCaptureId("one"),
        source_id=dk.SourceId("s"),
        revision_id=dk.SourceRevisionId("sha256:" + "0" * 64),
        processing_fingerprint="p",
        source_role="policy",
        coverage=None,
        evidence_count=2,
    )
    return EvidenceLedger(
        manifest=dk.EvidenceManifest(
            run_id=dk.DiscoveryRunId("run"),
            invocation_id=dk.StrategyInvocationId("invocation"),
            digest=dk.ContentHash("sha256:" + "1" * 64),
            limits=limits,
            captures=(header,),
        ),
        incomplete=frozenset(),
    )


def test_replay_is_charged_but_reuses_issuance() -> None:
    ledger = _ledger(limits=replace(LIMITS, max_total_bytes=6, max_issued_witnesses=1))
    first = ledger.admit(cursor=None, capture_id=None, byte_limit=3)
    second = ledger.admit(cursor=None, capture_id=None, byte_limit=3)
    entries = (PagePolicy.measure(excerpt=text_entry(text="abc", position=1)),)
    page = ledger.publish(position=first, entries=entries)
    assert page == ledger.publish(position=second, entries=entries)
    assert page.status is dk.EvidencePageStatus.MORE
    assert (ledger.usage.delivered_bytes, ledger.usage.witnesses, ledger.usage.reads) == (6, 1, 2)
    with pytest.raises(dk.EvidenceReadError) as error:
        _ = ledger.admit(cursor=page.next_cursor, capture_id=None, byte_limit=3)
    assert error.value.reason is dk.EvidenceReadReason.BYTE_ALLOWANCE_EXHAUSTED


def test_competing_publications_recheck_remaining_allowance() -> None:
    ledger = _ledger(limits=replace(LIMITS, max_total_bytes=5))
    left = ledger.admit(cursor=None, capture_id=None, byte_limit=3)
    right = ledger.admit(cursor=None, capture_id=None, byte_limit=3)
    entries = (PagePolicy.measure(excerpt=text_entry(text="ač", position=1)),)
    _ = ledger.publish(position=left, entries=entries)
    with pytest.raises(dk.EvidenceReadError) as error:
        _ = ledger.publish(position=right, entries=entries)
    assert error.value.reason is dk.EvidenceReadReason.BYTE_ALLOWANCE_EXHAUSTED
    assert ledger.usage.delivered_bytes == len("ač".encode())
    assert ledger.usage.witnesses == 1


@given(
    st.lists(st.sampled_from(["start", "continue", "abandon"]), min_size=1, max_size=24),
    st.integers(1, 12),
    st.integers(1, 24),
    st.integers(1, 2),
)
def test_issuance_sequences_follow_an_independent_ledger(
    actions: list[str], reads: int, total: int, slots: int
) -> None:
    limits = replace(
        LIMITS, max_page_reads=reads, max_total_bytes=total, max_issued_witnesses=slots
    )
    ledger = _ledger(limits=limits)
    used = charged = 0
    tokens: dict[int, dk.IssuedWitnessId] = {}
    cursor = None
    for action in actions:
        follow = action == "continue" and cursor is not None
        index = int(follow)
        payload = ("ač", "bb")[index]
        size = (3, 2)[index]
        expected = None
        if charged == reads:
            expected = dk.EvidenceReadReason.PAGE_READ_LIMIT
        elif used == total:
            expected = dk.EvidenceReadReason.BYTE_ALLOWANCE_EXHAUSTED
        else:
            charged += 1
            if action != "abandon":
                if used + size > total:
                    expected = dk.EvidenceReadReason.BYTE_ALLOWANCE_EXHAUSTED
                elif index not in tokens and len(tokens) == slots:
                    expected = dk.EvidenceReadReason.WITNESS_LIMIT
        observed = None
        try:
            position = ledger.admit(
                cursor=cursor if follow else None, capture_id=None, byte_limit=3
            )
            if action != "abandon":
                part = PagePolicy.measure(excerpt=text_entry(text=payload, position=index))
                page = ledger.publish(position=position, entries=(part,))
                assert expected is None
                token = page.entries[0].witness_id
                assert tokens.setdefault(index, token) == token
                assert len(set(tokens.values())) == len(tokens)
                used += size
                if not follow:
                    assert page.next_cursor is not None
                    assert cursor is None or cursor == page.next_cursor
                    cursor = page.next_cursor
        except dk.EvidenceReadError as error:
            observed = error.reason
        assert observed is expected
        assert (ledger.usage.reads, ledger.usage.delivered_bytes, ledger.usage.witnesses) == (
            charged,
            used,
            len(tokens),
        )
