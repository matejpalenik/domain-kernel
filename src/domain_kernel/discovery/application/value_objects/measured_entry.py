"""One indexed citation with the digest of its canonical typed content."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.shared.identifiers.content_hash import ContentHash
    from domain_kernel.sources.domain.models import RetainedExcerpt


@dataclass(frozen=True, slots=True, kw_only=True)
class MeasuredEntry:
    """One indexed citation with the digest of its canonical typed content."""

    excerpt: RetainedExcerpt
    size: int
    digest: ContentHash
