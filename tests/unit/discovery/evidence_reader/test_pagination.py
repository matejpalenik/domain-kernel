"""Check whole-entry prefix partitioning against independent list arithmetic."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

import domain_kernel as dk
from domain_kernel.discovery.application.policies.evidence.page_policy import PagePolicy
from tests.support.evidence_reader import text_entry


@given(
    st.lists(st.text(alphabet="a🌙č", min_size=1, max_size=8), min_size=1, max_size=18),
    st.integers(1, 48),
)
def test_prefix_never_skips_or_clips(parts: list[str], limit: int) -> None:
    entries = tuple(
        PagePolicy.measure(excerpt=text_entry(text=value, position=i))
        for i, value in enumerate(parts)
    )
    offset = 0
    while offset < len(parts):
        stop = offset
        while stop < len(parts) and len("".join(parts[offset : stop + 1]).encode()) <= limit:
            stop += 1
        if offset == stop:
            with pytest.raises(dk.EvidenceReadError) as error:
                _ = PagePolicy.page_prefix(entries=entries, start=offset, limit=limit)
            assert error.value.reason is dk.EvidenceReadReason.ENTRY_TOO_LARGE
            break
        assert (
            PagePolicy.page_prefix(entries=entries, start=offset, limit=limit)
            == entries[offset:stop]
        )
        offset = stop
