"""Discovery concept."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.sources.domain.models import SourceRevision

__all__ = ["_IndexedConcept"]


@dataclass(frozen=True, kw_only=True)
class _IndexedConcept:
    """A candidate concept indexed by designations, identifiers, and source revisions."""

    name: str
    terms: tuple[str, ...]
    identifiers: frozenset[str]
    sources: frozenset[SourceRevision]
