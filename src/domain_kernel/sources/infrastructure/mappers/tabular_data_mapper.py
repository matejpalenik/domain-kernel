"""Map normalized tabular cells to evidence tables with exact source coordinates."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.sources.domain.parsed import CellRange, CellValue, ParsedTable

if TYPE_CHECKING:
    from collections.abc import Sequence


@final
class TabularDataMapper:
    """Map normalized tabular cells to evidence tables with exact source coordinates."""

    @staticmethod
    def _column_name(*, number: int) -> str:
        """Translate a one-based column number to its worksheet name."""
        result = ""
        while number:
            number, remainder = divmod(number - 1, 26)
            result = chr(ord("A") + remainder) + result
        return result

    @staticmethod
    def _headings(*, header: Sequence[CellValue], width: int) -> tuple[str, ...]:
        """Disambiguate blank and duplicate headings using their coordinates."""
        headings: list[str] = []
        occupied: set[str] = set()
        for position in range(width):
            value = header[position] if position < len(header) else None
            coordinate = TabularDataMapper._column_name(number=position + 1)
            heading = (str(value).strip() if value is not None else "") or coordinate
            while heading in occupied:
                heading = f"{heading} ({coordinate})"
            headings.append(heading)
            occupied.add(heading)
        return tuple(headings)

    @staticmethod
    def cell_range(*, name: str, start: int, stop: int, width: int) -> CellRange:
        """Translate the outer row and column bounds to a source locator."""
        first = f"A{start}"
        last = f"{TabularDataMapper._column_name(number=width)}{stop}"
        return CellRange(sheet=name, cells=first if first == last else f"{first}:{last}")

    @staticmethod
    def from_cells(
        *,
        name: str,
        header_row: int,
        width: int,
        header: Sequence[CellValue],
        rows: Sequence[tuple[int, Sequence[CellValue]]],
    ) -> ParsedTable:
        """Preserve row positions while padding cells to the captured width."""
        return ParsedTable(
            name=name,
            columns=TabularDataMapper._headings(header=header, width=width),
            rows=tuple(tuple(cells) + (None,) * (width - len(cells)) for _, cells in rows),
            locator=TabularDataMapper.cell_range(
                name=name, start=header_row, stop=rows[-1][0] if rows else header_row, width=width
            ),
            row_locators=tuple(
                TabularDataMapper.cell_range(name=name, start=position, stop=position, width=width)
                for position, _ in rows
            ),
        )
