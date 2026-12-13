"""Discovery extraction repository."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
    from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


class ExtractionRepository(Protocol, metaclass=ABCMeta):
    """Persist fixed extraction intent and a completed typed result."""

    @abstractmethod
    async def reserve(self, *, intent: ExtractionIntent) -> None:
        """Record the exact request's inputs and prompt before calling a model."""

    @abstractmethod
    async def complete(self, *, draft: DiscoveryDraft, batch_size: int | None = None) -> None:
        """Store exactly one validated result for the reserved draft."""

    @abstractmethod
    async def draft(self, *, identifier: DiscoveryDraftId, scope: ModelScope) -> DiscoveryDraft:
        """Reload the exact completed draft in its owning workspace."""
