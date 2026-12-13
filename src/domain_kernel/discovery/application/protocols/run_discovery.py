"""Start, continue, and resume a durable discovery run."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from domain_kernel.discovery.application.commands.continue_discovery_command import (
        ContinueDiscoveryCommand,
    )
    from domain_kernel.discovery.application.commands.resume_discovery_command import (
        ResumeDiscoveryCommand,
    )
    from domain_kernel.discovery.application.commands.start_discovery_command import (
        StartDiscoveryCommand,
    )
    from domain_kernel.discovery.domain.snapshots.discovery_result import DiscoveryResult


class RunDiscovery(Protocol, metaclass=ABCMeta):
    """Start, continue, and resume a durable discovery run."""

    @abstractmethod
    async def discover(self, *, command: StartDiscoveryCommand) -> DiscoveryResult:
        """Register discovery intent before performing any inference or review preparation."""
        ...

    @abstractmethod
    async def continue_discovery(self, *, command: ContinueDiscoveryCommand) -> DiscoveryResult:
        """Open a linked run over the persisted deferred spans of a completed draft."""
        ...

    @abstractmethod
    async def resume(self, *, command: ResumeDiscoveryCommand) -> DiscoveryResult:
        """Recover the stored request, using its original prompt and source checkpoints."""
        ...
