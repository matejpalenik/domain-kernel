"""Hold the completed native document and its selected page status."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

    from docling_core.types.doc.document import DoclingDocument

    from domain_kernel.sources.domain.coverage import CoverageStatus

__all__ = ["_Conversion"]


@dataclass(frozen=True, kw_only=True)
class _Conversion:
    """Hold the completed native document and its selected page status."""

    document: DoclingDocument
    selected_pages: tuple[int, ...]
    page_status: Mapping[int, CoverageStatus]
    deferred_media: bool
