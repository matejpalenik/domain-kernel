"""A single complete or explicitly partial response, before SDK admission."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.enums.proposal_outcome import ProposalOutcome
    from domain_kernel.discovery.domain.identifiers.strategy_invocation_id import (
        StrategyInvocationId,
    )
    from domain_kernel.discovery.domain.value_objects.definition_proposal import DefinitionProposal
    from domain_kernel.discovery.domain.value_objects.discovery_answer import DiscoveryAnswer
    from domain_kernel.discovery.domain.value_objects.discovery_gap import DiscoveryGap
    from domain_kernel.discovery.domain.value_objects.reported_usage import ReportedUsage


@dataclass(frozen=True, slots=True, kw_only=True)
class ProposalBatch:
    """A single complete or explicitly partial response, before SDK admission."""

    invocation_id: StrategyInvocationId
    proposals: tuple[DefinitionProposal, ...]
    dispositions: tuple[DiscoveryAnswer, ...]
    outcome: ProposalOutcome
    gaps: tuple[DiscoveryGap, ...] = ()
    reported: ReportedUsage | None = None
    contract_major: int = 1
