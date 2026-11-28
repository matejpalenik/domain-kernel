"""Expose the Docling document input fields used during mapping."""

from __future__ import annotations

from typing import Protocol

__all__ = ["_DocumentInput"]


class _DocumentInput(Protocol):
    """Expose the Docling document input fields used during mapping."""

    @property
    def page_count(self) -> int:
        """Expose the provider page count."""
        ...
