"""Persist immutable preparations and releases within one scoped operation."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from domain_kernel.modeling.application.compilation_ports import CompilationTransaction

if TYPE_CHECKING:
    from domain_kernel.bundles import DomainModelBundle
    from domain_kernel.modeling.domain.publications import PreparedPublication
    from domain_kernel.publication.domain.authority import PublicationAuthorization
    from domain_kernel.publication.domain.identifiers.publication_id import PublicationId
    from domain_kernel.shared.application.results.page import Page
    from domain_kernel.shared.application.results.page_cursor import PageCursor
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
    from domain_kernel.shared.domain.value_objects.model_version import ModelVersion


class Authority(Protocol, metaclass=ABCMeta):
    """The host-observable local policy and grant boundary."""

    @property
    @abstractmethod
    def level(self) -> int:
        """Effective policy level."""

    @property
    @abstractmethod
    def revision(self) -> int:
        """Shared policy revision."""

    async def require(self, *, grant: PublicationAuthorization) -> None:
        """Hold a current grant through commitment."""

    async def register(self, *, grant: PublicationAuthorization) -> None:
        """Register a fresh host assertion."""

    async def withdraw(self, *, grant: PublicationAuthorization) -> None:
        """Invalidate the selected assertion."""

    async def strengthen(self, *, level: int, expected_revision: int) -> None:
        """Raise the minimum under a revision guard."""


class PublicationRepository(Protocol, metaclass=ABCMeta):
    """Store exact preparation and release snapshots without replacement."""

    @abstractmethod
    async def add_preparation(self, *, publication: PreparedPublication) -> None:
        """Save a ready or blocked preparation."""

    @abstractmethod
    async def preparation(
        self, *, scope: ModelScope, publication_id: PublicationId
    ) -> PreparedPublication:
        """Load a saved preparation in its exact workspace."""

    @abstractmethod
    async def list_preparations(
        self,
        *,
        scope: ModelScope,
        limit: int,
        cursor: PageCursor | None,
    ) -> Page[PreparedPublication]:
        """Page the stored preparation snapshots for this model."""

    @abstractmethod
    async def add_bundle(self, *, bundle: DomainModelBundle) -> None:
        """Claim the unique version and save its immutable authorization and content."""

    @abstractmethod
    async def bundle(self, *, scope: ModelScope, version: str) -> DomainModelBundle:
        """Read the exact registered version."""

    @abstractmethod
    async def lock_model(self, *, scope: ModelScope, version: str | None = None) -> None:
        """Serialize release writers and refuse occupied labels after taking the lock."""

    @abstractmethod
    async def latest(self, *, scope: ModelScope) -> DomainModelBundle | None:
        """Read the last released version by durable publication order."""

    @abstractmethod
    async def list_versions(
        self,
        *,
        scope: ModelScope,
        limit: int,
        cursor: PageCursor | None,
    ) -> Page[ModelVersion]:
        """Page the archived versions of this exact model."""


@runtime_checkable
class PublicationTransaction(CompilationTransaction, Protocol, metaclass=ABCMeta):
    """Bound repositories used by preparation and publication orchestration."""

    @property
    @abstractmethod
    def authority(self) -> Authority:
        """Return authority protected by this transaction."""

    @property
    @abstractmethod
    def publications(self) -> PublicationRepository:
        """Return the bound immutable publication repository."""
