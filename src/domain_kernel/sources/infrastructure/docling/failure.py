"""Expose the Docling failure fields used during mapping."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from domain_kernel.sources.infrastructure.docling.failure_category import _FailureCategory

__all__ = ["_Failure"]


class _Failure(Protocol):
    """Expose the Docling failure fields used during mapping."""

    @property
    def category(self) -> _FailureCategory | None:
        """Expose the provider category."""
        ...

    @property
    def page_no(self) -> int | None:
        """Expose the provider page no."""
        ...
