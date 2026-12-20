"""Discovery discovery runs."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
    from domain_kernel.discovery.domain.snapshots.discovery_result import DiscoveryResult
    from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
    from domain_kernel.shared.application.results.page import Page
    from domain_kernel.shared.application.results.page_cursor import PageCursor
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


class DiscoveryRuns(Protocol, metaclass=ABCMeta):
    """Read and version discovery state inside an operation transaction."""

    @abstractmethod
    async def add(self, *, run: DiscoveryRun) -> None:
        """Register the exact request before it can start work."""

    @abstractmethod
    async def get(self, *, scope: ModelScope, run_id: DiscoveryRunId) -> DiscoveryRun:
        """Read the current exact run in its owning model scope."""

    @abstractmethod
    async def guard(self, *, scope: ModelScope, run_id: DiscoveryRunId, version: int) -> None:
        """Hold an inspected checkpoint stable until review commits."""

    @abstractmethod
    async def aligned(self, *, scope: ModelScope, key: str) -> bool:
        """Check whether the paired extraction and alignment have already committed."""

    @abstractmethod
    async def save(self, *, run: DiscoveryRun, expected_version: int) -> None:
        """Compare and advance one persisted checkpoint."""

    @abstractmethod
    async def list(
        self,
        *,
        scope: ModelScope,
        limit: int,
        cursor: PageCursor | None,
    ) -> Page[DiscoveryResult]:
        """Read a bounded page of detached current run results."""
