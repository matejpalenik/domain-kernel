"""Bind the existing operation factory to discovery's persistence capabilities."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.protocols.discovery_transaction import DiscoveryTransaction
from domain_kernel.discovery.application.protocols.extraction_transaction import (
    ExtractionTransaction,
)
from domain_kernel.shared.errors.missing_capability_error import MissingCapabilityError

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from domain_kernel.shared.application.protocols.catalog_transaction import CatalogTransaction
    from domain_kernel.shared.application.protocols.unit_of_work_factory import UnitOfWorkFactory


@final
class DiscoveryResources:
    """Check the required persistence capability when each operation acquires it."""

    def __init__(self, *, resources: UnitOfWorkFactory[CatalogTransaction]) -> None:
        """Capture the client's operation factory without opening a session."""
        self._resources = resources

    @asynccontextmanager
    async def discovery(self) -> AsyncGenerator[DiscoveryTransaction]:
        """Yield the scoped run repository and the operation's transaction."""
        async with self._resources() as transaction:
            if not isinstance(transaction, DiscoveryTransaction):
                raise MissingCapabilityError(message="Configure durable discovery run persistence.")

            yield transaction

    @asynccontextmanager
    async def extraction(self) -> AsyncGenerator[ExtractionTransaction]:
        """Yield the draft repository and the operation's transaction."""
        async with self._resources() as transaction:
            if not isinstance(transaction, ExtractionTransaction):
                raise MissingCapabilityError(message="Configure durable extraction persistence.")

            yield transaction
