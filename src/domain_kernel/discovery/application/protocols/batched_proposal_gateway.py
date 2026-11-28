"""Discovery batched proposal gateway."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import Protocol, runtime_checkable


@runtime_checkable
class BatchedProposalGateway(Protocol, metaclass=ABCMeta):
    """Opt a staged gateway into bounded proposal persistence."""

    @property
    @abstractmethod
    def batch_proposals(self) -> bool:
        """Whether the proposal count limit applies to each stored batch."""
