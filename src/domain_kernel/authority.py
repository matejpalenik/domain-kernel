"""Host administration of the workspace's local publication authority."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, final

from domain_kernel._composition import transaction_resources
from domain_kernel._settings import load_settings
from domain_kernel.modeling.application.publication_ports import PublicationTransaction
from domain_kernel.publication.domain.authority import AuthorizationError, PublicationAuthorization

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from domain_kernel.configuration import ConfigurationInput
    from domain_kernel.modeling.application.publication_ports import Authority


@final
class PublicationAuthority:
    """Host-only writes. The embedding host must restrict access to this capability."""

    def __init__(self, *, config: ConfigurationInput) -> None:
        """Use the same workspace configuration as the host's publishing client."""
        settings = load_settings(config=config)
        self._level = settings.configuration.authorization.level
        self._resources = transaction_resources(settings=settings)

    @asynccontextmanager
    async def _open(self) -> AsyncGenerator[Authority]:
        async with self._resources() as transaction:
            if not isinstance(transaction, PublicationTransaction):
                raise AuthorizationError
            async with transaction.begin():
                yield transaction.authority

    async def register(self, *, approval: PublicationAuthorization) -> None:
        """Make a newly authorized revision observable to subsequent publishers."""
        async with self._open() as authority:
            await authority.register(grant=approval)

    async def withdraw(self, *, approval: PublicationAuthorization) -> None:
        """Withdraw a previously registered approval for future effects."""
        async with self._open() as authority:
            await authority.withdraw(grant=approval)

    async def strengthen(self, *, expected_revision: int) -> None:
        """Explicitly apply the configured minimum and advance the policy revision."""
        async with self._open() as authority:
            await authority.strengthen(level=self._level, expected_revision=expected_revision)
