"""Discovery bound claim."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.identified_claim import IdentifiedClaim
from domain_kernel.discovery.application.schemas.claims.linked_qualifier import LinkedQualifier
from domain_kernel.discovery.application.schemas.claims.located_mention import LocatedMention


class BoundClaim(IdentifiedClaim):
    """An admitted occurrence with resolved participants and structured qualifiers."""

    preferred_name: str
    mention: LocatedMention | None
    subject: LocatedMention | None
    object: LocatedMention | None
    modality: str | None
    qualifiers: list[LinkedQualifier]
