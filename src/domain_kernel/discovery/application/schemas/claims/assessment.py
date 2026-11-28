"""Discovery assessment."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.verdict import Verdict


class Assessment(ClosedRecord):
    """Auditable outcome for a particular claim formulation and verification stage."""

    stage: str
    claim_id: str
    meaning: str
    verdict: Verdict | None
    status: str
    detail: str
