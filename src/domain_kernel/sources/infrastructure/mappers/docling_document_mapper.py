"""Map native Docling documents and chunks to evidence-bearing SDK parts."""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING, final

from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.errors.resource_limit_error import ResourceLimitError
from domain_kernel.shared.errors.source_read_error import SourceReadError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.sources.domain.coverage import CoverageStatus, CoverageUnit
from domain_kernel.sources.domain.parsed import DocumentSpan, ParsedTable, ParsedText
from domain_kernel.sources.infrastructure.docling.media_item import _MediaItem
from domain_kernel.sources.infrastructure.docling.region import _Region
from domain_kernel.sources.infrastructure.docling.table import _Table
from domain_kernel.sources.infrastructure.docling.text import _Text
from domain_kernel.sources.infrastructure.docling.track_source import _TrackSource

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping, Sequence

    from docling_core.types.doc.items.key_value import KeyValueItem

    from domain_kernel.sources.domain.models import ProcessingLimits
    from domain_kernel.sources.infrastructure.docling.conversion import _Conversion
    from domain_kernel.sources.infrastructure.docling.result import _Result


@final
class DoclingDocumentMapper:
    """Map native Docling documents and chunks to evidence-bearing SDK parts."""

    @staticmethod
    def page_status(*, result: _Result, selected: Sequence[int]) -> dict[int, CoverageStatus]:
        """Map explicit empty, unreadable, and deferred pages."""
        status: dict[int, CoverageStatus] = {}
        for page in result.pages:
            parsed = page.parsed_page
            if (
                parsed is not None
                and parsed.has_lines
                and not (parsed.textline_cells or parsed.bitmap_resources)
            ):
                status[page.page_no] = CoverageStatus.EMPTY
        for error in result.errors:
            deferred = error.category is not None and error.category.value in {
                "timeout",
                "capacity",
            }
            outcome = CoverageStatus.DEFERRED if deferred else CoverageStatus.UNREADABLE
            if error.page_no is not None:
                status[error.page_no] = outcome
            elif deferred:
                for number in selected:
                    _ = status.setdefault(number, outcome)
        return status

    @staticmethod
    def _document_table(*, table: _Table, number: int, limits: ProcessingLimits) -> ParsedTable:
        """Map table cells and retain the original page provenance."""
        data = table.data
        if data.num_rows * data.num_cols > limits.max_table_cells:
            raise ResourceLimitError(
                message="Keep document table cells within the configured limit."
            )
        grid = data.grid
        width = data.num_cols
        header = grid[0] if grid and all(cell.column_header for cell in grid[0]) else ()
        fields = tuple(
            f"{index + 1}: {header[index].text}" if header else f"Column {index + 1}"
            for index in range(width)
        )
        rows = tuple(tuple(cell.text or None for cell in row) for row in grid[bool(header) :])
        page = table.prov[0].page_no if table.prov else None
        name = f"Page {page} table {number}" if page is not None else f"Table {number}"
        return ParsedTable(
            name=name,
            columns=fields,
            rows=rows,
            locator=DocumentSpan(page=page, section=name, start=0, end=max(1, len(rows))),
        )

    @staticmethod
    def _section(*, item: _Text, heading: str | None) -> str | None:
        """Use the timed media track as the section name when present."""
        if isinstance(item, _MediaItem):
            for track in item.source:
                if isinstance(track, _TrackSource):
                    return f"media/{track.start_time:.6f}/{track.end_time:.6f}"
        return heading

    @staticmethod
    def _page(*, document_item: _Text | _Table | _Region) -> int | None:
        """Read the original page number from the first native anchor."""
        return document_item.prov[0].page_no if document_item.prov else None

    @staticmethod
    def _page_parts(
        *,
        selected: Sequence[int],
        lines: Mapping[int, list[str]],
        table_pages: set[int],
        picture_pages: set[int],
        page_status: Mapping[int, CoverageStatus],
    ) -> Iterator[ParsedText | CoverageUnit]:
        """Map page text and report coverage for unavailable material."""
        for page in selected:
            text = "\n".join(lines.get(page, ()))
            status = page_status.get(page)
            if text:
                yield ParsedText(text=text, locator=DocumentSpan(page=page, start=0, end=len(text)))
            elif page not in table_pages:
                yield CoverageUnit(
                    locator=DocumentSpan(page=page, start=0, end=1),
                    status=(
                        CoverageStatus.UNSUPPORTED
                        if status is CoverageStatus.EMPTY and page in picture_pages
                        else status or CoverageStatus.UNREADABLE
                    ),
                )
                continue
            if status is CoverageStatus.DEFERRED or status is CoverageStatus.UNREADABLE:
                yield CoverageUnit(
                    locator=DocumentSpan(page=page, section="incomplete", start=0, end=1),
                    status=status,
                )

    @staticmethod
    def _key_value_parts(*, item: KeyValueItem) -> Iterator[ParsedText]:
        """Preserve the original cell IDs and directed links as evidence text."""
        links: dict[int, list[tuple[str, int]]] = defaultdict(list)
        for link in item.graph.links:
            links[link.source_cell_id].append((link.label.value, link.target_cell_id))
        for index, cell in enumerate(item.graph.cells):
            text = CanonicalJson.encode(
                value={
                    "cell": cell.cell_id,
                    "role": cell.label.value,
                    "text": cell.text,
                    "outgoing_links": tuple(links.get(cell.cell_id, ())),
                }
            ).decode()
            yield ParsedText(
                text=text,
                locator=DocumentSpan(
                    page=cell.prov.page_no if cell.prov is not None else None,
                    section=f"item/{item.self_ref}/cells",
                    start=index,
                    end=index + 1,
                ),
            )

    @staticmethod
    def _parts(  # noqa: C901, PLR0912 - One ordered traversal preserves headings and page attribution.
        *,
        converted: _Conversion,
        limits: ProcessingLimits,
    ) -> Iterator[ParsedText | ParsedTable | CoverageUnit]:
        """Map document items in provider order with their source positions."""
        from docling_core.types.doc.common.content_layer import ContentLayer  # noqa: PLC0415
        from docling_core.types.doc.items.key_value import KeyValueItem  # noqa: PLC0415

        pages: dict[int, list[str]] = {}
        table_pages: set[int] = set()
        picture_pages: set[int] = set()
        selected = set(converted.selected_pages)
        heading: str | None = None
        offset = table_number = 0
        for item, _ in converted.document.iterate_items(included_content_layers=set(ContentLayer)):
            if isinstance(item, _Text):
                text = item.text.strip()
                if not text:
                    continue
                page = DoclingDocumentMapper._page(document_item=item)
                if selected and page is not None:
                    if page in selected:
                        pages.setdefault(page, []).append(text)
                    continue
                if item.label in {"section_header", "title"}:
                    heading = text[:512]
                yield ParsedText(
                    text=text,
                    locator=DocumentSpan(
                        page=page,
                        section=DoclingDocumentMapper._section(item=item, heading=heading),
                        start=offset,
                        end=offset + len(text),
                    ),
                )
                offset += len(text) + 1
            elif isinstance(item, _Table):
                page = DoclingDocumentMapper._page(document_item=item)
                if selected and page not in selected:
                    continue
                table_number += 1
                if table_number > limits.max_tables:
                    raise ResourceLimitError(
                        message="Keep document tables within the configured limit."
                    )
                if page is not None:
                    table_pages.add(page)
                yield DoclingDocumentMapper._document_table(
                    table=item, number=table_number, limits=limits
                )
            elif isinstance(item, KeyValueItem):
                yield from DoclingDocumentMapper._key_value_parts(item=item)
            elif isinstance(item, _Region) and item.label in {"picture", "formula"}:
                page = DoclingDocumentMapper._page(document_item=item)
                if not selected or page in selected:
                    if page is not None:
                        picture_pages.add(page)
                    yield CoverageUnit(
                        locator=DocumentSpan(
                            page=page, section=f"item/{item.self_ref}", start=0, end=1
                        ),
                        status=CoverageStatus.UNSUPPORTED,
                    )
        yield from DoclingDocumentMapper._page_parts(
            selected=converted.selected_pages,
            lines=pages,
            table_pages=table_pages,
            picture_pages=picture_pages,
            page_status=converted.page_status,
        )

    @staticmethod
    def from_document(
        *, converted: _Conversion, limits: ProcessingLimits
    ) -> Iterator[ParsedText | ParsedTable | CoverageUnit]:
        """Map parsed parts and carry empty or deferred coverage when needed."""
        parts = DoclingDocumentMapper._parts(converted=converted, limits=limits)
        first = next(parts, None)
        if first is not None:
            yield first
            yield from parts
        if converted.deferred_media:
            yield CoverageUnit(
                locator=DocumentSpan(section="media/untranscribed", start=0, end=1),
                status=CoverageStatus.DEFERRED,
            )
        elif first is None:
            yield CoverageUnit(locator=DocumentSpan(start=0, end=1), status=CoverageStatus.EMPTY)

    @staticmethod
    def from_chunks(
        *, chunks: Iterable[object], selected_pages: Sequence[int]
    ) -> Iterator[ParsedText]:
        """Convert native chunks to exact page and item anchors, preserving their order."""
        from docling_core.transforms.chunker.doc_chunk import DocChunk  # noqa: PLC0415 - Optional chunking adapter.

        selected = set(selected_pages)
        for index, chunk in enumerate(chunks):
            if not isinstance(chunk, DocChunk):
                raise SourceReadError(message="Docling chunk is missing native source references.")
            if not chunk.text.strip():
                continue
            items = chunk.meta.doc_items
            if not items:
                raise SourceReadError(message="Docling chunk is missing its source document items.")
            pages = sorted({p.page_no for item in items for p in item.prov})
            if selected and (not pages or not selected.issuperset(pages)):
                continue
            digest = Hashing.hash_json(value=tuple(item.self_ref for item in items))
            refs = f"{items[0].self_ref}..{items[-1].self_ref}/{digest.value}"
            section = f"docling-chunk/{index}/pages/{','.join(map(str, pages))}/items/{refs}"
            if chunk.meta.headings:
                section = (section + "/heading/" + " / ".join(chunk.meta.headings))[:512]
            yield ParsedText(
                text=chunk.text,
                locator=DocumentSpan(
                    page=pages[0] if len(pages) == 1 else None,
                    section=section,
                    start=0,
                    end=len(chunk.text),
                ),
            )
