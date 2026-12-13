"""Discovery verdict."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.field_decision import FieldDecision


class Verdict(ClosedRecord):
    """A field-by-field evidence assessment keyed by the SDK-issued identity."""

    claim_id: str
    meaning: FieldDecision
    actor: FieldDecision
    object: FieldDecision
    recipient: FieldDecision
    modality: FieldDecision
    conditions: FieldDecision
    exceptions: FieldDecision
    reason: str
