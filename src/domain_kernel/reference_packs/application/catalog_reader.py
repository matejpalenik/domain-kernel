"""Bounded access to a catalog manifest and its pinned assets."""

from typing import Protocol


class CatalogReader(Protocol):
    """Read one asset relative to a previously approved root."""

    async def read(self, *, relative_path: str, max_bytes: int) -> bytes:
        """Return at most the approved number of bytes, or reject the asset."""
        ...
