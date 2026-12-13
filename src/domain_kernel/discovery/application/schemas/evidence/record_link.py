"""The provider's wire record for a relationship's exact role witnesses."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.evidence.witness import Witness
from domain_kernel.discovery.application.schemas.model.record import _Record


class RecordLink(_Record):
    """The exact evidence for the owning record and each role occurrence."""

    anchor: Witness
    source: Witness
    target: Witness
