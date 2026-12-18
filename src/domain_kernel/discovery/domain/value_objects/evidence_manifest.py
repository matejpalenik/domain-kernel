"""The immutable ordered scope and effective allowances for one strategy execution."""

from __future__ import annotations

from dataclasses import dataclass

from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
from domain_kernel.discovery.domain.identifiers.strategy_invocation_id import (
    StrategyInvocationId,
)
from domain_kernel.discovery.domain.value_objects.evidence_capture import EvidenceCapture
from domain_kernel.discovery.domain.value_objects.evidence_read_limits import EvidenceReadLimits
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation


@dataclass(frozen=True, slots=True, kw_only=True)
class EvidenceManifest:
    """The immutable ordered scope and effective allowances for one strategy execution."""

    run_id: DiscoveryRunId
    invocation_id: StrategyInvocationId
    digest: ContentHash
    captures: tuple[EvidenceCapture, ...]
    limits: EvidenceReadLimits

    def __post_init__(self) -> None:
        """Detach the ordered capture sequence."""
        RuntimeTypeValidation.require_exact(
            value=self.run_id, expected=DiscoveryRunId, field="run id"
        )
        RuntimeTypeValidation.require_exact(
            value=self.invocation_id, expected=StrategyInvocationId, field="invocation id"
        )
        RuntimeTypeValidation.require_exact(value=self.digest, expected=ContentHash, field="digest")
        RuntimeTypeValidation.require_exact(
            value=self.limits, expected=EvidenceReadLimits, field="limits"
        )
        items = SequenceValidation.snapshot_sequence(
            items=self.captures, item_type=EvidenceCapture, field="Authorized captures"
        )
        if len({item.id for item in items}) != len(items):
            raise ValueError("Select each processing capture once.")
        object.__setattr__(self, "captures", items)
