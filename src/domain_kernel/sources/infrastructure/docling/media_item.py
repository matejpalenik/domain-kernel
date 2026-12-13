"""Expose the Docling media item fields used during mapping."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Sequence


__all__ = ["_MediaItem"]


@runtime_checkable
class _MediaItem(Protocol):
    """Expose the Docling media item fields used during mapping."""

    @property
    def source(self) -> Sequence[object]:
        """Expose the provider source."""
        ...
