"""An opaque continuation for the same invocation, filter and page size."""

from dataclasses import dataclass, field

from domain_kernel.shared.identifiers.opaque_identifier import OpaqueIdentifier


@dataclass(frozen=True)
class EvidenceCursor(OpaqueIdentifier):
    """An opaque continuation for the same invocation, filter and page size."""

    value: str = field(repr=False)
