"""Discovery verdicts."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.aggregate.verdict import Verdict
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class Verdicts(ClosedRecord):
    """Verifier response indexed to the inspected candidate list."""

    verdicts: list[Verdict]
