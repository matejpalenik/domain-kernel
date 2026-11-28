"""Bind role witnesses to the exact captured record."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.discovery.application.policies.evidence.evidence_binding_policy import (
    EvidenceBindingPolicy,
)
from domain_kernel.discovery.domain.value_objects.binding_witness import BindingWitness
from domain_kernel.discovery.domain.value_objects.schema_record_binding import SchemaRecordBinding
from domain_kernel.sources.domain.parsed import CellRange

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.schemas.evidence.record_link import RecordLink
    from domain_kernel.discovery.application.schemas.evidence.witness import Witness

CAPTURE = PromptLoader.read(name="records/capture.md", suffix="\n")

VERIFY = PromptLoader.read(name="records/verify.md", suffix="\n")


class RecordLinkPolicy:
    """Require both roles to belong to the same captured record."""

    @staticmethod
    def _witness(*, item: Witness, inputs: tuple[InferenceInput, ...]) -> BindingWitness | None:
        """Reopen a schema witness against the issued source frame."""
        if not 1 <= item.citation <= len(inputs) or not item.quote.strip():
            return None

        part = inputs[item.citation - 1]
        if len(part.evidence) != 1:
            return None

        quote = (
            item.quote
            if part.text.count(item.quote) == 1
            else EvidenceBindingPolicy.exact_quote(text=part.text, quote=item.quote)
        )
        if quote is None:
            return None

        return BindingWitness(evidence=part.evidence[0], quote=quote)

    @staticmethod
    def _row(*, witness: BindingWitness) -> tuple[str, str] | None:
        """Identify the exact source table and row cited by the witness."""
        locator = witness.evidence.locator
        if not isinstance(locator, CellRange):
            return None

        rows = set(re.findall(r"[0-9]+", locator.cells))

        return (locator.sheet, next(iter(rows))) if len(rows) == 1 else None

    @staticmethod
    def _same_table_row(*, link: RecordLink, inputs: tuple[InferenceInput, ...]) -> bool:
        """Require the linked record roles to refer to the same source row."""
        parts = (link.anchor, link.source, link.target)
        if len({item.citation for item in parts}) != 1:
            return False

        text = inputs[link.anchor.citation - 1].text

        return any(all(item.quote in line for item in parts) for line in text.splitlines())

    @staticmethod
    def bind(*, link: RecordLink, inputs: tuple[InferenceInput, ...]) -> SchemaRecordBinding | None:
        """Bind one within-record link, rejecting inexact, cross-revision and cross-row roles."""
        anchor = RecordLinkPolicy._witness(item=link.anchor, inputs=inputs)
        source = RecordLinkPolicy._witness(item=link.source, inputs=inputs)
        target = RecordLinkPolicy._witness(item=link.target, inputs=inputs)
        if anchor is None or source is None or target is None or source == target:
            return None

        witnesses = (anchor, source, target)
        if len({item.evidence.source for item in witnesses}) != 1:
            return None

        if any(
            isinstance(item.evidence.locator, CellRange) or inputs[mention.citation - 1].is_table
            for item, mention in zip(
                witnesses, (link.anchor, link.source, link.target), strict=True
            )
        ):
            rows = {RecordLinkPolicy._row(witness=item) for item in witnesses}
            if (None in rows or len(rows) != 1) and not RecordLinkPolicy._same_table_row(
                link=link, inputs=inputs
            ):
                return None

        return SchemaRecordBinding(anchor=anchor, source=source, target=target)
