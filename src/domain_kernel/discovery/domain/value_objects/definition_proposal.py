"""A keyed detached body with independent evidence for sparse child assertions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.proposal_assertion import ProposalAssertion
    from domain_kernel.discovery.domain.value_objects.proposal_citation import ProposalCitation
    from domain_kernel.shared.domain.value_objects.authored_content import AuthoredContent


@dataclass(frozen=True, slots=True, kw_only=True)
class DefinitionProposal:
    """A keyed detached body with independent evidence for sparse child assertions."""

    key: str
    content: AuthoredContent
    question_ids: tuple[str, ...]
    citations: tuple[ProposalCitation, ...]
    support: ProposalAssertion
    exceptions: tuple[ProposalAssertion, ...] = ()
