"""Accumulate admitted entries, checked facets, and specific rejection reasons."""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = ["_AppliedReview"]


@dataclass(kw_only=True)
class _AppliedReview:
    """Accumulate admitted entries, checked facets, and specific rejection reasons."""

    names: list[str] = field(default_factory=list)
    facets: list[int] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
