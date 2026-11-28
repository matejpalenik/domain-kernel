"""Expose the Docling data fields used during mapping."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.sources.infrastructure.docling.cell import _Cell

__all__ = ["_Data"]


class _Data(Protocol):
    """Expose the Docling data fields used during mapping."""

    @property
    def num_rows(self) -> int:
        """Expose the provider num rows."""
        ...

    @property
    def num_cols(self) -> int:
        """Expose the provider num cols."""
        ...

    @property
    def grid(self) -> Sequence[Sequence[_Cell]]:
        """Expose the provider grid."""
        ...
