"""Project exact, selectable spans from pinned capture, without changing its locators."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import replace
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.policies.coverage.omission_windows_policy import (
    OmissionWindowsPolicy,
)
from domain_kernel.discovery.application.schemas.omissions.window import Window
from domain_kernel.discovery.domain.value_objects.schema_record_binding import SchemaRecordBinding

if TYPE_CHECKING:
    from collections.abc import Iterator

    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.value_objects.span import Span

_LINES = re.compile(r"[^\r\n]+")
_NUMBERED_HEADING = re.compile(r"(\d+(?:\.\d+)*\.|\d+(?:\.\d+)+)\s+\S")
_MARKDOWN_HEADING = re.compile(r"(#{1,6})\s+\S")
_WIDTH = 384


type _Slice = tuple[int, int, tuple[int, ...], bool, int | None, int | None]


class SchemaSpansPolicy:
    """Locate the evidence spans that support a structured schema row."""

    @staticmethod
    def bind_record(*, anchor: Span, source: Span, target: Span) -> SchemaRecordBinding | None:
        """Check one captured row or explicit heading scope, never mere page proximity."""
        if (
            source == target
            or anchor.passage != source.passage
            or source.passage != target.passage
            or anchor.evidence != source.evidence
            or source.evidence != target.evidence
        ):
            return None

        if anchor.row is not None:
            if not anchor.row == source.row == target.row:
                return None
        else:
            common = anchor.scope
            shorter, longer = sorted((source.scope, target.scope), key=len)
            if not (
                anchor.heading
                and common
                and shorter[: len(common)] == common
                and longer[: len(shorter)] == shorter
            ):
                return None

        return SchemaRecordBinding(
            anchor=anchor.witness(), source=source.witness(), target=target.witness()
        )

    @staticmethod
    def by_passage(*, spans: dict[str, Span]) -> dict[int, list[Span]]:
        """Group issued span references by their original passage."""
        grouped: dict[int, list[Span]] = defaultdict(list)
        for span in spans.values():
            grouped[span.passage].append(span)

        return grouped

    @staticmethod
    def prose_lines(*, text: str) -> Iterator[tuple[int, int, tuple[int, ...], bool]]:
        """Locate complete nonblank lines and their enclosing structural scopes."""
        # A new top-level or sibling heading starts a new scope even if its label repeats.
        numbered: list[tuple[tuple[str, ...], int]] = []
        markdown: list[tuple[int, int]] = []
        for line in _LINES.finditer(text):
            value = line[0].strip()
            if not value:
                continue

            start = line.start() + len(line[0]) - len(line[0].lstrip())
            end = start + len(value)
            heading = False
            if match := _NUMBERED_HEADING.match(value):
                path = tuple(match[1].rstrip(".").split("."))
                while numbered and path[: len(numbered[-1][0])] != numbered[-1][0]:
                    _ = numbered.pop()

                if numbered and numbered[-1][0] == path:
                    _ = numbered.pop()

                numbered.append((path, start))
                heading = True
            elif match := _MARKDOWN_HEADING.match(value):
                numbered.clear()
                level = len(match[1])
                while markdown and markdown[-1][0] >= level:
                    _ = markdown.pop()

                markdown.append((level, start))
                heading = True

            scope = tuple(offset for _, offset in (*markdown, *numbered))
            yield start, end, scope, heading

    @staticmethod
    def prose(*, text: str) -> Iterator[_Slice]:
        """Subdivide structural lines into bounded spans for inference."""
        for start, end, scope, heading in SchemaSpansPolicy.prose_lines(text=text):
            for item in OmissionWindowsPolicy.partition(
                text=text, window=Window(citation=1, start=start, end=end), width=_WIDTH
            ):
                yield item.start, item.end, scope, heading and item.start == start, None, None

    @staticmethod
    def cells(*, text: str) -> Iterator[_Slice]:
        """Issue citation spans for the selected table cells."""
        start, end = OmissionWindowsPolicy.table_field(text=text, name="rows")
        pos = start + 1
        row = 0
        decode = json.JSONDecoder().raw_decode
        while pos < end - 1:
            row += 1
            pos += 1  # Opening row bracket.
            column = 0
            while text[pos] != "]":
                column += 1
                stop = decode(text, pos)[1]
                yield pos, stop, (), False, row, column
                pos = stop
                if text[pos] == ",":
                    pos += 1

            pos += 2  # Closing row bracket and optional comma.

    @staticmethod
    def render(*, part: InferenceInput, spans: list[Span]) -> InferenceInput:
        """Render the offered evidence spans for the captured provider frame."""
        if not spans:
            return part

        if not part.is_table:
            return replace(part, text="\n".join(f"[{item.id}] {item.quote}" for item in spans))

        lines = [OmissionWindowsPolicy.table_header(text=part.text)]
        row = None
        for item in spans:
            if row != item.row:
                row = item.row
                lines.append(f"Row {row}:")

            lines.append(f"[{item.id}] column {item.column}: {item.quote}")

        return replace(part, text="\n".join(lines))
