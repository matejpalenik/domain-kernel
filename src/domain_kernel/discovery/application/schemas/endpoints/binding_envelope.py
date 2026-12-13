"""Discovery binding envelope."""

from __future__ import annotations

from typing import Literal

from domain_kernel.discovery.application.policies.endpoints.endpoint_contract_policy import VERSION
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.endpoints.edge_binding import EdgeBinding


class BindingEnvelope(ClosedRecord):
    """SDK-generated binding data outside the provider-facing proposal schema."""

    contract: Literal["evidence-bound-v2", "evidence-bound-v3"] = VERSION
    concepts: dict[str, str]
    edges: list[EdgeBinding]
