"""Order and measure typed evidence before whole-entry pagination."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.enums.evidence_read_reason import EvidenceReadReason
from domain_kernel.discovery.domain.errors.evidence_read_error import EvidenceReadError
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.hashing import Hashing
from domain_kernel.sources.domain.parsed import CellRange, DocumentSpan, ParsedText, StatementSpan
from domain_kernel.sources.domain.parsed_codec import part_value

if TYPE_CHECKING:
    from domain_kernel.sources.domain.models import RetainedExcerpt
    from domain_kernel.sources.domain.parsed import EvidenceLocator
from domain_kernel.discovery.application.value_objects.measured_entry import MeasuredEntry

MAX_PAGE_ENTRIES = 1024
MAX_CAPTURE_BYTES = 64 * 1024 * 1024
MAX_LOCATOR_BYTES = 4096


class PagePolicy:
    """Order and measure typed evidence before whole-entry pagination."""

    @staticmethod
    def _coordinate(value: str) -> tuple[int, str, int, str]:
        """Compare row and column numerically without parsing unbounded integers."""
        match = re.fullmatch(r"([A-Z]+)([1-9]\d*)", value)
        if match is None:
            raise EvidenceReadError(reason=EvidenceReadReason.CAPTURE_MISMATCH)
        column, row = match[1], match[2]
        # Compare by digit count first. This also handles long A1 labels without huge integers.
        return len(row), row, len(column), column

    @staticmethod
    def locator_key(locator: EvidenceLocator) -> tuple[int | str, ...]:
        """Order by kind, natural coordinates and exact spelling independently of locale."""
        if isinstance(locator, DocumentSpan):
            return 0, locator.page or 0, locator.section or "", locator.start, locator.end
        if isinstance(locator, StatementSpan):
            return 1, locator.start, locator.end
        if isinstance(locator, CellRange):
            start, _, end = locator.cells.replace("$", "").partition(":")
            return (
                2,
                locator.sheet,
                *PagePolicy._coordinate(start),
                *PagePolicy._coordinate(end or start),
                locator.cells,
            )
        return 3, locator.key

    @staticmethod
    def measure(*, excerpt: RetainedExcerpt) -> MeasuredEntry:
        """Match the evidence resolver's UTF-8 excerpt, including typed structured fields."""
        part = excerpt.part
        content = (
            part.text.encode()
            if isinstance(part, ParsedText)
            else CanonicalJson.encode(value=part_value(part=part))
        )
        return MeasuredEntry(
            excerpt=excerpt, size=len(content), digest=Hashing.hash_bytes(content=content)
        )

    @staticmethod
    def page_prefix(
        *, entries: tuple[MeasuredEntry, ...], start: int, limit: int
    ) -> tuple[MeasuredEntry, ...]:
        """Return a maximal whole-entry page without skipping a large first entry."""
        stop = start
        remaining = limit
        for entry in entries[start : start + MAX_PAGE_ENTRIES]:
            if entry.size > remaining:
                if stop == start:
                    raise EvidenceReadError(
                        reason=EvidenceReadReason.ENTRY_TOO_LARGE, required=entry.size, limit=limit
                    )
                break
            remaining -= entry.size
            stop += 1
        return entries[start:stop]
