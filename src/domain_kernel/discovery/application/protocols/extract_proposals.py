"""Capture evidence and return an exact validated proposal draft."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from domain_kernel.discovery.application.commands.extract_captured_proposals_command import (
        ExtractCapturedProposalsCommand,
    )
    from domain_kernel.discovery.application.commands.extract_proposals_command import (
        ExtractProposalsCommand,
    )
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft


class ExtractProposals(Protocol, metaclass=ABCMeta):
    """Capture evidence and return an exact validated proposal draft."""

    @abstractmethod
    def for_discovery(self) -> ExtractProposals:
        """Apply v23 limits only to the coordinated workflow, not standalone extraction."""
        ...

    @abstractmethod
    def require_discovery(self) -> None:
        """Reject gateways that cannot accept structured discovery requests."""
        ...

    @property
    @abstractmethod
    def workflow_profile(self) -> str | None:
        """The execution profile of the configured staged gateway, when available."""
        ...

    @abstractmethod
    async def extract(self, *, command: ExtractProposalsCommand) -> DiscoveryDraft:
        """Return a validated result or a stored replay for the same requested extraction."""
        ...

    @abstractmethod
    async def extract_captured(self, *, command: ExtractCapturedProposalsCommand) -> DiscoveryDraft:
        """Recover or execute a request with its original schema, prompt and context."""
        ...
