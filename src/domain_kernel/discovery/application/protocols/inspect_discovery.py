"""Inspect persisted discovery and evidence without invoking a gateway."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.snapshots.discovery_result import DiscoveryResult
    from domain_kernel.discovery.domain.value_objects.discovery_coverage import DiscoveryCoverage
    from domain_kernel.discovery.domain.value_objects.held_relationship import HeldRelationship
    from domain_kernel.discovery.domain.value_objects.relationship_binding import (
        RelationshipBinding,
    )
    from domain_kernel.shared.application.results.page import Page
    from domain_kernel.shared.application.results.page_cursor import PageCursor
    from domain_kernel.sources.domain.models import SourceRevision
from abc import ABCMeta, abstractmethod
from typing import Protocol


class InspectDiscovery(Protocol, metaclass=ABCMeta):
    """Inspect persisted discovery and evidence without invoking a gateway."""

    @abstractmethod
    async def get(self, *, run_id: DiscoveryRunId) -> DiscoveryResult:
        """Return a run independently of any inference configuration."""
        ...

    @abstractmethod
    async def bindings(
        self, *, run_id: DiscoveryRunId, source: SourceRevision
    ) -> tuple[RelationshipBinding, ...]:
        """Read resolved bindings from one exact source in a run."""
        ...

    @abstractmethod
    async def held_relationships(
        self, *, run_id: DiscoveryRunId, source: SourceRevision
    ) -> tuple[HeldRelationship, ...]:
        """Read verified claims awaiting endpoint review."""
        ...

    @abstractmethod
    async def coverage(
        self, *, run_id: DiscoveryRunId, source: SourceRevision
    ) -> DiscoveryCoverage | None:
        """Read persisted omission coverage for a captured source."""
        ...

    @abstractmethod
    async def list(self, *, limit: int, cursor: PageCursor | None) -> Page[DiscoveryResult]:
        """Page through this workspace's persisted runs."""
        ...
