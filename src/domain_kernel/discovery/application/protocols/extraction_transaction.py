"""Discovery extraction transaction."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from domain_kernel.shared.application.protocols.transaction import Transaction

if TYPE_CHECKING:
    from domain_kernel.discovery.application.protocols.extraction_repository import (
        ExtractionRepository,
    )


@runtime_checkable
class ExtractionTransaction(Transaction, Protocol, metaclass=ABCMeta):
    """Join extraction snapshots with the operation lease and replay outcome."""

    @property
    @abstractmethod
    def extraction(self) -> ExtractionRepository:
        """The extraction repository sharing this transaction."""
