"""Expose the Docling cell fields used during mapping."""

from __future__ import annotations

from typing import Protocol

__all__ = ["_Cell"]


class _Cell(Protocol):
    """Expose the Docling cell fields used during mapping."""

    @property
    def text(self) -> str:
        """Expose the provider text."""
        ...

    @property
    def column_header(self) -> bool:
        """Expose the provider column header."""
        ...
