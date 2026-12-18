"""Propose sourced support for the whole meaning or one exact child."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.proposal_group import ProposalGroup
    from domain_kernel.shared.domain.value_objects.attribution_selector import AttributionSelector
    from domain_kernel.shared.domain.value_objects.definition_support import (
        Qualification,
        SourcedOrigin,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ProposalAssertion:
    """Propose sourced support for the whole meaning or one exact child."""

    origin: SourcedOrigin
    groups: tuple[ProposalGroup, ...]
    qualifications: tuple[Qualification, ...]
    selector: AttributionSelector | None = None
