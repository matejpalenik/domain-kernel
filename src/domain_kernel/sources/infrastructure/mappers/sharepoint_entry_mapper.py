"""Map validated Microsoft Graph drive items to scoped source entries."""

from __future__ import annotations

from typing import TYPE_CHECKING, final

from domain_kernel.sources.application.contracts import ReaderLocation, SourceEntry

if TYPE_CHECKING:
    from domain_kernel.sources.infrastructure.sharepoint.item import _Item


@final
class SharePointEntryMapper:
    """Map validated Microsoft Graph drive items to scoped source entries."""

    @staticmethod
    def from_item(*, item: _Item, parts: tuple[str, ...], reader: str, scope: str) -> SourceEntry:
        """Preserve the captured location, provider identity, and ETag."""
        return SourceEntry(
            location=ReaderLocation(reader=reader, path="/".join((*parts, item.name))),
            kind=item.kind,
            provider_scope=scope,
            provider_item_id=item.id,
            provider_version=item.etag,
        )
