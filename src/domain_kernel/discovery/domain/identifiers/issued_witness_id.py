"""An opaque reference to evidence delivered during one invocation."""

from dataclasses import dataclass, field

from domain_kernel.shared.identifiers.opaque_identifier import OpaqueIdentifier


@dataclass(frozen=True)
class IssuedWitnessId(OpaqueIdentifier):
    """An opaque reference to evidence delivered during one invocation."""

    value: str = field(repr=False)
