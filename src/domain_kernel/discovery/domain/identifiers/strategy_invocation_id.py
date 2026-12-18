"""One execution of the selected strategy, including its request retries."""

from dataclasses import dataclass

from domain_kernel.shared.identifiers.opaque_identifier import OpaqueIdentifier


@dataclass(frozen=True)
class StrategyInvocationId(OpaqueIdentifier):
    """One execution of the selected strategy, including its request retries."""
