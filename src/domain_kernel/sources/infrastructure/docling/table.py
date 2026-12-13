"""Expose the Docling table fields used during mapping."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.sources.infrastructure.docling.data import _Data
    from domain_kernel.sources.infrastructure.docling.provenance import _Provenance

__all__ = ["_Table"]


@runtime_checkable
class _Table(Protocol):
    """Expose the Docling table fields used during mapping."""

    @property
    def data(self) -> _Data:
        """Expose the provider data."""
        ...

    @property
    def prov(self) -> Sequence[_Provenance]:
        """Expose the provider prov."""
        ...
