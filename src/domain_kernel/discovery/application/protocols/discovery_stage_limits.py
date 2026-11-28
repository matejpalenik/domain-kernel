"""Discovery discovery stage limits."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import Protocol, runtime_checkable


@runtime_checkable
class DiscoveryStageLimits(Protocol, metaclass=ABCMeta):
    """Expose a stricter host budget for retryable discovery stages."""

    @property
    @abstractmethod
    def discovery_stage_attempts(self) -> int:
        """The host's maximum number of attempts per discovery stage."""
