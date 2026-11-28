"""Discovery binding contract gateway."""

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import Protocol, runtime_checkable


@runtime_checkable
class BindingContractGateway(Protocol, metaclass=ABCMeta):
    """Distinguish a workflow profile from its optional endpoint binding contract."""

    @property
    @abstractmethod
    def binding_contract(self) -> str | None:
        """The configured relationship binding contract, when selected."""
