"""Discovery verdicts."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.verdict import Verdict


class Verdicts(ClosedRecord):
    """Decisions may arrive in any order."""

    verdicts: list[Verdict]
