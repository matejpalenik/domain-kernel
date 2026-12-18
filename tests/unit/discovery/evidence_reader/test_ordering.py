"""Check natural A1 order with an independent coordinate oracle."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from domain_kernel import CellRange, DocumentSpan, ExternalLocation, StatementSpan
from domain_kernel.discovery.application.policies.evidence.page_policy import PagePolicy


@given(st.lists(st.tuples(st.integers(1, 1000), st.integers(0, 3)), min_size=1, max_size=50))
def test_cell_order_matches_numeric_inventory(coordinates: list[tuple[int, int]]) -> None:
    letters = ("A", "Z", "AA", "AB")

    def cell(row: int, column: int) -> CellRange:
        return CellRange(sheet="s", cells=f"{letters[column]}{row}")

    unordered = [cell(*item) for item in coordinates]
    assert sorted(unordered, key=PagePolicy.locator_key) == [
        cell(*item) for item in sorted(coordinates)
    ]


def test_order_uses_locator_type_and_exact_spelling() -> None:
    expected = [
        DocumentSpan(page=2, start=1, end=4),
        DocumentSpan(page=10, start=1, end=4),
        StatementSpan(start=1, end=4),
        CellRange(sheet="s", cells="$A$2"),
        CellRange(sheet="s", cells="A2"),
        ExternalLocation(key="abc"),
        ExternalLocation(key="å"),
    ]
    assert sorted(expected[3:] + expected[:3], key=PagePolicy.locator_key) == expected
