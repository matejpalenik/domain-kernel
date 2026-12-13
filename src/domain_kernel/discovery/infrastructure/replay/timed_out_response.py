"""Discovery timed out response."""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["_TimedOutResponse"]


@dataclass(frozen=True, kw_only=True)
class _TimedOutResponse:
    """The local deadline elapsed and provider usage remains unknown."""

    timeout_seconds: float
