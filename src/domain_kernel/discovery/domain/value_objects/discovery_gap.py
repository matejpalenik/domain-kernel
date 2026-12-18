"""One unresolved matter, optionally with a concrete question for the host."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscoveryGap:
    """One unresolved matter, optionally with a concrete question for the host."""

    id: str
    question_id: str
    reason: str
    clarification: str | None = None
