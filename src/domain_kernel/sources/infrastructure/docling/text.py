"""Expose the Docling text fields used during mapping."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.sources.infrastructure.docling.provenance import _Provenance

__all__ = ["_Text"]


@runtime_checkable
class _Text(Protocol):
    """Expose the Docling text fields used during mapping."""

    @property
    def text(self) -> str:
        """Expose the provider text."""
        ...

    @property
    def label(self) -> str:
        """Expose the provider label."""
        ...

    @property
    def prov(self) -> Sequence[_Provenance]:
        """Expose the provider prov."""
        ...
