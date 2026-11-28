"""Expose the Docling failure category fields used during mapping."""

from __future__ import annotations

from typing import Protocol

__all__ = ["_FailureCategory"]


class _FailureCategory(Protocol):
    """Expose the Docling failure category fields used during mapping."""

    @property
    def value(self) -> str:
        """Expose the provider value."""
        ...
