"""Load each resident processing once and evict before admitting replacement work."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.policies.evidence.page_policy import (
    MAX_CAPTURE_BYTES,
    PagePolicy,
)
from domain_kernel.discovery.domain.enums.evidence_read_reason import EvidenceReadReason
from domain_kernel.discovery.domain.errors.evidence_read_error import EvidenceReadError
from domain_kernel.shared.errors.domain_kernel_error import DomainKernelError
from domain_kernel.sources.application.file_parsing import run_parser
from domain_kernel.sources.domain.parsed import ParsedTable

if TYPE_CHECKING:
    from domain_kernel.discovery.application.value_objects.authorized_capture import (
        AuthorizedCapture,
    )
    from domain_kernel.discovery.application.value_objects.measured_entry import MeasuredEntry
    from domain_kernel.discovery.domain.identifiers.evidence_capture_id import EvidenceCaptureId
    from domain_kernel.sources.application.service import Sources
    from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId
    from domain_kernel.sources.domain.models import RetainedExcerpt

_MAX_SLOTS = 2


@final
class EvidenceCache:
    """Load each resident processing once and evict before admitting replacement work."""

    def __init__(self, *, sources: Sources, captures: tuple[AuthorizedCapture, ...]) -> None:
        """Reserve at most two complete capture working sets, including active loads."""
        self._sources = sources
        self._captures = captures
        self._locks = tuple(asyncio.Lock() for _ in captures)
        self._slots = asyncio.Semaphore(value=_MAX_SLOTS)
        self._loading = 0
        self._resident: OrderedDict[int, tuple[MeasuredEntry, ...]] = OrderedDict()
        self.peak_resident_bytes = 0
        self.peak_slots = 0

    async def by_citation(
        self, *, capture_id: EvidenceCaptureId
    ) -> dict[EvidenceId, MeasuredEntry]:
        """Resolve a group of selected witnesses from one exact pinned capture."""
        for index, capture in enumerate(self._captures):
            if capture.header.id == capture_id:
                return {item.excerpt.evidence.id: item for item in await self.get(index=index)}
        raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_UNAVAILABLE)

    async def get(self, *, index: int) -> tuple[MeasuredEntry, ...]:
        """Coalesce concurrent access to the same pinned capture."""
        async with self._locks[index]:
            if index in self._resident:
                self._resident.move_to_end(index)
                return self._resident[index]
            async with self._slots:
                if len(self._resident) + self._loading >= _MAX_SLOTS:
                    del self._resident[next(iter(self._resident))]
                self._loading += 1
                self.peak_slots = max(self.peak_slots, len(self._resident) + self._loading)
                try:
                    capture = self._captures[index]
                    try:
                        items = await self._sources.load_capture(pin=capture.pin)
                    except Exception as error:
                        if isinstance(error, DomainKernelError):
                            raise
                        # Third-party parsers and resolvers can raise arbitrary failures containing
                        # paths or credentials. Translate only at the untrusted adapter boundary.
                        raise EvidenceReadError(
                            reason=EvidenceReadReason.EVIDENCE_UNAVAILABLE
                        ) from None
                    entries = await run_parser(
                        parse=lambda: EvidenceCache._index(items=items, capture=capture)
                    )
                    self._resident[index] = entries
                    self.peak_resident_bytes = max(
                        self.peak_resident_bytes,
                        sum(item.size for group in self._resident.values() for item in group),
                    )
                    return entries
                finally:
                    self._loading -= 1

    @staticmethod
    def _index(
        *, items: tuple[RetainedExcerpt, ...], capture: AuthorizedCapture
    ) -> tuple[MeasuredEntry, ...]:
        """Validate the selected inventory and sort it once per resident capture."""
        selected: list[MeasuredEntry] = []
        remaining = MAX_CAPTURE_BYTES
        allowed = capture.allowed
        excluded = {
            item.part.locator
            for item in items
            if allowed is not None and item.evidence.id not in allowed
        }
        for item in items:
            if allowed is not None and item.evidence.id not in allowed:
                continue
            if isinstance(item.part, ParsedTable) and excluded.intersection(item.part.row_locators):
                raise EvidenceReadError(reason=EvidenceReadReason.CAPTURE_NOT_AUTHORIZED)
            entry = PagePolicy.measure(excerpt=item)
            remaining -= entry.size
            if remaining < 0:
                raise EvidenceReadError(
                    reason=EvidenceReadReason.MATERIALIZATION_LIMIT, limit=MAX_CAPTURE_BYTES
                )
            selected.append(entry)
        if len(selected) != capture.header.evidence_count:
            raise EvidenceReadError(reason=EvidenceReadReason.CAPTURE_MISMATCH)
        selected.sort(
            key=lambda item: (
                PagePolicy.locator_key(item.excerpt.evidence.locator),
                item.excerpt.evidence.id.value,
            )
        )
        return tuple(selected)
