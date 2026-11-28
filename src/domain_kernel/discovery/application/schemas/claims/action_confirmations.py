"""Discovery action confirmations."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.action_confirmation import (
    ActionConfirmation,
)
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord


class ActionConfirmations(ClosedRecord):
    """Confirmation for each previously admitted, newly reflexive edge."""

    confirmations: list[ActionConfirmation]
