"""Discovery edge binding."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.endpoints.endpoint_reference import (
    EndpointReference,
)


class EdgeBinding(ClosedRecord):
    """The stable identity handoff for one relationship occurrence."""

    claim_id: str
    proposal_name: str | None
    source: EndpointReference | None
    target: EndpointReference | None
    evidence: list[Anchor]
    identity_evidence: list[Anchor]
    origin_claim_ids: list[str]
    reason: str | None
    previous_source: EndpointReference | None = None
    previous_target: EndpointReference | None = None
