"""Discovery profiled discovery gateway."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import Protocol, runtime_checkable


@runtime_checkable
class ProfiledDiscoveryGateway(Protocol, metaclass=ABCMeta):
    """Expose versioned execution settings for a restartable discovery workflow."""

    @property
    @abstractmethod
    def discovery_profile(self) -> str | None:
        """The workflow's stable execution identity, when it supplies one."""
