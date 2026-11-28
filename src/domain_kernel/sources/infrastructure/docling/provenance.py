"""Expose the Docling provenance fields used during mapping."""

from __future__ import annotations

from typing import Protocol

__all__ = ["_Provenance"]


class _Provenance(Protocol):
    """Expose the Docling provenance fields used during mapping."""

    @property
    def page_no(self) -> int:
        """Expose the provider page no."""
        ...
