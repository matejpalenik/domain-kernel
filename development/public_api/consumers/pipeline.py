"""Inspect exact evidence through the public package under a controlled invocation."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import domain_kernel as dk

if TYPE_CHECKING:
    from contextlib import AbstractAsyncContextManager

    def open_fixture() -> AbstractAsyncContextManager[
        tuple[dk.EvidenceReader, dk.EvidenceManifest]
    ]:
        """The isolated verification harness supplies this fixture."""
        ...


async def evidence(*, reader: dk.EvidenceReader, manifest: dk.EvidenceManifest) -> None:
    """Use only the public reader and detached manifest supplied by the owner."""
    (capture,) = manifest.captures
    page = await reader.page(capture_id=capture.id, byte_limit=256)
    (entry,) = page.entries
    if (
        page.status is not dk.EvidencePageStatus.COMPLETE
        or page.next_cursor is not None
        or entry.revision_id != capture.revision_id
        or not isinstance(entry.part, dk.ParsedText)
        or entry.part.text != "Suppliers notify buyers."
        or page.consumed_bytes != len(entry.part.text.encode())
    ):
        raise RuntimeError("The installed reader returned inconsistent evidence.")


async def main() -> None:
    """Exercise the reader, then verify that the retained handle has expired."""
    async with open_fixture() as (reader, manifest):
        await evidence(reader=reader, manifest=manifest)
    try:
        _ = await reader.page(byte_limit=256)
    except dk.EvidenceReadError as error:
        if error.reason is dk.EvidenceReadReason.INVOCATION_REVOKED:
            return
        raise
    raise RuntimeError("Reader access survived invocation completion.")


if __name__ == "__main__":
    asyncio.run(main())
