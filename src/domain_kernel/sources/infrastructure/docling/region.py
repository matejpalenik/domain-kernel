"""Expose the Docling region fields used during mapping."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.sources.infrastructure.docling.provenance import _Provenance

__all__ = ["_Region"]


@runtime_checkable
class _Region(Protocol):
    """Expose the Docling region fields used during mapping."""

    @property
    def label(self) -> str:
        """Expose the provider label."""
        ...

    @property
    def self_ref(self) -> str:
        """Expose the provider self ref."""
        ...

    @property
    def prov(self) -> Sequence[_Provenance]:
        """Expose the provider prov."""
        ...
