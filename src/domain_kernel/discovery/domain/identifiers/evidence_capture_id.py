"""One authorized processing of an exact source revision."""

from dataclasses import dataclass

from domain_kernel.shared.identifiers.opaque_identifier import OpaqueIdentifier


@dataclass(frozen=True)
class EvidenceCaptureId(OpaqueIdentifier):
    """One authorized processing of an exact source revision."""
