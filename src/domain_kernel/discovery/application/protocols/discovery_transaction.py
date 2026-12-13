"""Discovery discovery transaction."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from domain_kernel.shared.application.protocols.transaction import Transaction

if TYPE_CHECKING:
    from domain_kernel.discovery.application.protocols.discovery_runs import DiscoveryRuns


@runtime_checkable
class DiscoveryTransaction(Transaction, Protocol, metaclass=ABCMeta):
    """Bind the run repository and operation leases to one session."""

    @property
    @abstractmethod
    def discovery_runs(self) -> DiscoveryRuns:
        """The run repository sharing this transaction."""
