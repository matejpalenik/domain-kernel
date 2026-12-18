"""Supply test clocks and faulting transactions during synchronous client composition."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from domain_kernel import Client
from domain_kernel import client as client_module

if TYPE_CHECKING:
    from domain_kernel import ClientConfiguration, ClientIntegrations
    from domain_kernel._settings import RuntimeSettings
    from domain_kernel.shared.application.protocols.catalog_transaction import CatalogTransaction
    from domain_kernel.shared.application.protocols.unit_of_work_factory import UnitOfWorkFactory


def client_with_transactions(
    *,
    config: ClientConfiguration,
    transactions: UnitOfWorkFactory[CatalogTransaction],
    integrations: ClientIntegrations | None = None,
) -> Client:
    """Bind one client, restoring normal composition before any operation can run."""

    def resources(*, settings: RuntimeSettings) -> UnitOfWorkFactory[CatalogTransaction]:
        _ = settings
        return transactions

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(client_module, "transaction_resources", resources)
        return Client(config=config, integrations=integrations)
