"""Discovery bound repairs."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.bound_repair import BoundRepair
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.mention_input import MentionInput


class BoundRepairs(ClosedRecord):
    """Repair selected occurrences using a fresh batch-local mention table."""

    mentions: list[MentionInput]
    claims: list[BoundRepair]
