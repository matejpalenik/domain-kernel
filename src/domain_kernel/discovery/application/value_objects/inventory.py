"""Discovery inventory."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.policies.evidence.schema_spans_policy import (
    SchemaSpansPolicy,
)
from domain_kernel.discovery.application.value_objects.span import Span

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.inference_input import InferenceInput


@dataclass(frozen=True, kw_only=True)
class Inventory:
    """Only addresses in this projection may be returned in this request."""

    spans: dict[str, Span]
    inputs: tuple[InferenceInput, ...]

    @classmethod
    def issue(cls, *, corpus: tuple[InferenceInput, ...], selected: tuple[int, ...]) -> Inventory:
        """Build stable aliases only for the parents selected for this request."""
        issued: dict[str, Span] = {}
        for i in selected:
            part = corpus[i]
            if len(part.evidence) != 1:
                continue

            rows = (
                SchemaSpansPolicy.cells(text=part.text)
                if part.is_table
                else SchemaSpansPolicy.prose(text=part.text)
            )
            for ordinal, (start, end, scope, heading, row, column) in enumerate(rows, 1):
                key = f"E{i + 1}.{ordinal}"
                issued[key] = Span(
                    id=key,
                    passage=i + 1,
                    start=start,
                    end=end,
                    evidence=part.evidence[0],
                    quote=part.text[start:end],
                    scope=scope,
                    heading=heading,
                    row=row,
                    column=column,
                )

        by_passage = SchemaSpansPolicy.by_passage(spans=issued)

        return cls(
            spans=issued,
            inputs=tuple(
                SchemaSpansPolicy.render(part=corpus[i], spans=by_passage.get(i + 1, []))
                for i in selected
            ),
        )

    def restrict(
        self, *, corpus: tuple[InferenceInput, ...], ids: set[str], byte_limit: int
    ) -> Inventory:
        """Render only offered options, keeping even the annotations within the budget."""
        spans = {key: row for key, row in self.spans.items() if key in ids}
        offered: dict[str, Span] = {}
        inputs: list[InferenceInput] = []
        for passage, rows in SchemaSpansPolicy.by_passage(spans=spans).items():
            part = SchemaSpansPolicy.render(part=corpus[passage - 1], spans=rows)
            size = len(part.text.encode())
            if size <= byte_limit:
                byte_limit -= size
                inputs.append(part)
                offered.update((row.id, row) for row in rows)

        return Inventory(spans=offered, inputs=tuple(inputs))
