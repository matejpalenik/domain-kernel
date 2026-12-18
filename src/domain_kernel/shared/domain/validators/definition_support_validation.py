"""Verify scoped attribution from detached definitions without retrieving an original."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.shared.domain.enums.evidence_basis import EvidenceBasis
from domain_kernel.shared.domain.value_objects.attribution_selector import AttributionIndex, digest
from domain_kernel.shared.domain.value_objects.definition_support import (
    AttributionException,
    ConfirmedOrigin,
    EvidenceWitness,
    ProposedSupport,
    SourcedOrigin,
)
from domain_kernel.sources.domain.statements import StatementOrigin

if TYPE_CHECKING:
    from domain_kernel.projects.domain.identifiers.project_id import ProjectId
    from domain_kernel.shared.domain.types.definition_body import DefinitionBody
    from domain_kernel.shared.identifiers.content_hash import ContentHash
    from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId
    from domain_kernel.sources.domain.models import Evidence


def support_basis(proposed: ProposedSupport) -> EvidenceBasis:
    """Preserve the legacy fallback for a local assertion without evidentiary claims."""
    if isinstance(proposed.origin, SourcedOrigin):
        return proposed.origin.basis
    if isinstance(proposed.origin, ConfirmedOrigin):
        return EvidenceBasis.STATEMENT
    return EvidenceBasis.HYPOTHESIS


def assertion_digest(claim: ProposedSupport | AttributionException) -> ContentHash:
    """Identify an assertion independently of group and witness order."""
    groups = sorted(
        (group.selected, sorted(digest(witness).value for witness in group.witnesses))
        for group in claim.evidence
    )
    qualifications = sorted(digest(item).value for item in claim.qualifications)
    target = claim.selector if isinstance(claim, AttributionException) else None
    return digest((target, claim.origin, qualifications, groups))


def _check_claim(
    targets: AttributionIndex,
    meaning: str,
    claim: ProposedSupport | AttributionException,
    inventory: dict[EvidenceId, Evidence],
    used: set[EvidenceId],
) -> None:
    selector = claim.selector if isinstance(claim, AttributionException) else None
    if selector is not None:
        targets.check(selector=selector)
    for limit in claim.qualifications:
        if limit.target is not None:
            targets.check(selector=limit.target)
    if isinstance(claim.origin, ConfirmedOrigin):
        citation = inventory.get(claim.origin.statement)
        if citation is None or not isinstance(citation.source.origin, StatementOrigin):
            raise ValueError("missing_statement_revision")
        used.add(citation.id)
    for group in claim.evidence:
        for witness in group.witnesses:
            item = inventory.get(witness.id)
            if item is None:
                raise ValueError("incomplete_witness_group")
            if witness != EvidenceWitness.cite(
                evidence=item, meaning=meaning, selector=selector, role=witness.role
            ):
                raise ValueError("mismatched_support_witness")
            used.add(witness.id)


def check_inventory(  # noqa: PLR0913 - Separate local target, citation inventory and proof.
    body: DefinitionBody,
    meaning: str,
    proposed: ProposedSupport,
    *,
    evidence: tuple[Evidence, ...],
    project_id: ProjectId,
    proof: tuple[EvidenceId, ...] = (),
) -> None:
    """Resolve all witnesses and expression references in their exact local inventory."""
    inventory = {item.id: item for item in evidence}
    if any(item.source.project_id != project_id for item in inventory.values()):
        raise ValueError("foreign_support_evidence")
    used: set[EvidenceId] = set()
    targets = AttributionIndex(body=body)
    for claim in (proposed, *proposed.exceptions):
        _check_claim(targets, meaning, claim, inventory, used)
    if (
        used.intersection(proof)
        or len(set(proof)) != len(proof)
        or used.union(proof) != inventory.keys()
    ):
        raise ValueError("invalid_support_inventory")
