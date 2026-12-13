"""Discovery repair choice."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.held.endpoint_choice import EndpointChoice


class RepairChoice(ClosedRecord):
    """A targeted repair for a batch-local relationship."""

    index: int
    source: EndpointChoice | None
    target: EndpointChoice | None
