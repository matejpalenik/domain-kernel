"""Graph drive item metadata used by the SharePoint reader."""

from __future__ import annotations

from pydantic import BaseModel, Field

from domain_kernel.sources.application.contracts import SourceEntryKind
from domain_kernel.sources.infrastructure.sharepoint.parent import _Parent

__all__ = ["_Item"]


class _Item(BaseModel):
    """Graph drive item metadata used by the SharePoint reader."""

    id: str
    name: str
    etag: str | None = Field(default=None, alias="eTag")
    size: int = 0
    file: dict[str, object] | None = None
    folder: dict[str, object] | None = None
    remote: dict[str, object] | None = Field(default=None, alias="remoteItem")
    url: str | None = Field(default=None, alias="webUrl")
    parent: _Parent | None = Field(default=None, alias="parentReference")

    @property
    def kind(self) -> SourceEntryKind:
        """Classify the item from the file, folder, and remote facets."""
        if self.remote is not None:
            return SourceEntryKind.LINK
        if self.folder is not None and self.file is None:
            return SourceEntryKind.FOLDER
        return SourceEntryKind.FILE if self.file is not None else SourceEntryKind.LINK
