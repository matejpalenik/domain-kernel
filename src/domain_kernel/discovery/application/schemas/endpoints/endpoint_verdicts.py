"""Discovery endpoint verdicts."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.endpoints.endpoint_verdict import EndpointVerdict


class EndpointVerdicts(ClosedRecord):
    """The endpoint batch response keyed by claim ID."""

    verdicts: list[EndpointVerdict]
