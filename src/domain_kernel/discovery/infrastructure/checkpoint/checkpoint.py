"""Discovery checkpoint."""

from __future__ import annotations

from pydantic import BaseModel, Field

from domain_kernel.discovery.application.schemas.claims.alias import Alias
from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
from domain_kernel.discovery.application.schemas.claims.batch_result import BatchResult
from domain_kernel.discovery.application.schemas.claims.finding import Finding
from domain_kernel.discovery.application.schemas.claims.verified_alias import VerifiedAlias
from domain_kernel.discovery.application.schemas.decisions.audit import Audit as DecisionsAudit
from domain_kernel.discovery.application.schemas.held.recovery import Recovery
from domain_kernel.discovery.application.schemas.omissions.follow_up import FollowUp
from domain_kernel.discovery.application.schemas.omissions.window_receipt import WindowReceipt
from domain_kernel.discovery.infrastructure.checkpoint.receipt import Receipt


class Checkpoint(BaseModel):
    """An immutable stage snapshot referenced by the run's small completion pointer."""

    stage: str
    batches: list[BatchResult]
    aliases: dict[str, Alias | VerifiedAlias]
    edge_findings: dict[str, Finding]
    receipts: list[Receipt]
    endpoint_evidence: dict[str, list[Anchor]] = Field(default_factory=dict)
    held_recovery: Recovery = Field(default_factory=Recovery)
    omission_windows: list[WindowReceipt] = Field(default_factory=list)
    focused_omissions: list[FollowUp] = Field(default_factory=list)
    endpoint_decisions: DecisionsAudit | None = None
