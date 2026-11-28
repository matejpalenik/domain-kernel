"""Discovery bound claims."""

from __future__ import annotations

from domain_kernel.discovery.application.schemas.claims.bound_draft import BoundDraft
from domain_kernel.discovery.application.schemas.claims.closed_record import ClosedRecord
from domain_kernel.discovery.application.schemas.claims.mention_input import MentionInput


class BoundClaims(ClosedRecord):
    """Extract or supplement one batch using a table of cited participants."""

    mentions: list[MentionInput]
    claims: list[BoundDraft]
