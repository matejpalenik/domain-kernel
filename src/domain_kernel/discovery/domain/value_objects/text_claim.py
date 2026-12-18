"""An exact half-open Unicode range in the original issued text."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True, kw_only=True)
class TextClaim:
    """An exact half-open Unicode range in the original issued text."""

    start: int
    end: int
    quote: str = field(repr=False)
