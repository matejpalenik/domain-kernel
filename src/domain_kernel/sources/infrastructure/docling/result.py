"""Expose the conversion status, native document, and page outcomes."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence

    from docling.datamodel.base_models import Page
    from docling_core.types.doc.document import DoclingDocument

    from domain_kernel.sources.infrastructure.docling.document_input import _DocumentInput
    from domain_kernel.sources.infrastructure.docling.failure import _Failure
    from domain_kernel.sources.infrastructure.docling.failure_category import _FailureCategory

__all__ = ["_Result"]


class _Result(Protocol):
    """Expose the conversion status, native document, and page outcomes."""

    @property
    def status(self) -> _FailureCategory:
        """Expose the provider status."""
        ...

    @property
    def document(self) -> DoclingDocument:
        """Expose the provider document."""
        ...

    @property
    def errors(self) -> Sequence[_Failure]:
        """Expose the provider errors."""
        ...

    @property
    def input(self) -> _DocumentInput:
        """Expose the provider input."""
        ...

    @property
    def pages(self) -> Sequence[Page]:
        """Expose the provider pages."""
        ...
