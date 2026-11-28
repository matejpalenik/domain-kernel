"""Discovery endpoint choice."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class EndpointChoice(ClosedRecord):
    """A candidate key and its exact occurrence within the edge evidence."""

    key: str | None
    quote: str
