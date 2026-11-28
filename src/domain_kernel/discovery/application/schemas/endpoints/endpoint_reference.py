"""Discovery endpoint reference."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.located_mention import LocatedMention


class EndpointReference(ClosedRecord):
    """An occurrence and the resolved assembly identity, if known."""

    occurrence: LocatedMention
    concept_key: str | None
