"""Effective limits on a detached response, including optional reported data."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class ProposalLimits:
    """Effective limits on a detached response, including optional reported data."""

    max_proposals: int = 256
    max_collection: int = 4096
    max_bytes: int = 4194304

    def __post_init__(self) -> None:
        """Reject ambiguous or nonpositive limits."""
        if any(
            type(x) is not int or x <= 0
            for x in (self.max_proposals, self.max_collection, self.max_bytes)
        ):
            raise ValueError("Supply positive proposal limits.")
