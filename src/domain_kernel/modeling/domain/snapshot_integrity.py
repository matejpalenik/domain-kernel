"""Translate a captured reviewed candidate into the exact portable release values."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.modeling.domain.portable.bundle import (
    AcceptanceObservation,
    DomainModelBundle,
    PortableCandidate,
    PreparedRelease,
    ValidationReceipt,
    content_digest,
    ordered_candidate,
    preparation_digest,
)
from domain_kernel.modeling.domain.portable.records import (
    RetainedContent,
    RetainedRevision,
    ReviewedSupport,
)
from domain_kernel.modeling.domain.snapshots import Candidate
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from domain_kernel.modeling.domain.snapshots import PreparedPublication
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.identifiers.content_hash import ContentHash


__all__ = [
    "DomainModelBundle",
    "candidate_digest",
    "portable_candidate",
    "prepared_digest",
    "prepared_release",
    "restored_candidate",
]


def _retained(item: Definition) -> RetainedRevision:
    support = item.support
    if support is None:
        raise ValueError("A retained revision needs reviewed support")
    return RetainedRevision(
        id=item.id,
        scope=item.scope,
        revision=item.revision,
        name=item.name,
        display_name=item.display_name,
        meaning=item.meaning,
        aliases=tuple(item.aliases),
        body=item.body,
        terminology=item.terminology,
        origin=item.origin,
        status=item.status,
        basis=item.basis,
        decision_ids=tuple(item.decision_ids),
        baseline_definition_id=item.baseline_definition_id,
        replacement_ids=tuple(item.replacement_ids),
        schema_origins=tuple(item.schema_origins),
        evidence=tuple(item.evidence),
        support=ReviewedSupport(
            scope=support.scope,
            definition_id=support.definition_id,
            revision=support.revision,
            origin=support.origin,
            qualifications=support.qualifications,
            evidence=support.evidence,
            exceptions=support.exceptions,
            content_digest=support.content_digest,
            binding_digest=support.binding_digest,
            decision_ids=tuple(d.id for d in support.decisions),
        ),
    )


def portable_candidate(candidate: Candidate) -> PortableCandidate:
    """Select the reviewed fields and preserve every declared direct pin."""
    content = candidate.content
    return ordered_candidate(
        PortableCandidate(
            id=candidate.id,
            scope=candidate.scope,
            kind=candidate.kind,
            description=candidate.description,
            workspace_revision=candidate.workspace_revision,
            review_snapshot_version=candidate.review_snapshot_version,
            review_snapshot_hash=candidate.review_snapshot_hash,
            content_hash=candidate.content_hash,
            reference_pack=candidate.reference_pack,
            baseline=candidate.baseline,
            dependencies=tuple(candidate.dependencies),
            dependency_bundles=tuple(candidate.dependency_bundles),
            content=RetainedContent(
                definitions=tuple(_retained(d) for d in content.definitions),
                retired_definitions=tuple(_retained(d) for d in content.retired_definitions),
                source_alignments=tuple(content.source_alignments),
                reference_dispositions=tuple(content.reference_dispositions),
            ),
            decision_summaries=candidate.decision_summaries,
            discovery_scopes=candidate.discovery_scopes,
            nonblocking_questions=tuple(candidate.nonblocking_questions),
        )
    )


def candidate_digest(*, candidate: Candidate) -> ContentHash:
    """Bind the selected meaning. Incomplete private snapshots have their own namespace."""
    if any(
        d.support is None
        for d in (*candidate.content.definitions, *candidate.content.retired_definitions)
    ):
        return Hashing.hash_json(
            value=RecordCodec.to_value(
                value=(
                    "incomplete-candidate",
                    candidate.scope,
                    candidate.kind,
                    candidate.description,
                    candidate.reference_pack,
                    candidate.baseline,
                    candidate.dependencies,
                    candidate.content,
                    candidate.review_snapshot_hash,
                    candidate.publication_issues,
                )
            )
        )
    return content_digest(portable_candidate(candidate))


def prepared_release(publication: PreparedPublication) -> PreparedRelease:
    """Project the exact eligible receipt, excluding private diagnostic history."""
    if not publication.ready:
        raise ValueError("Cannot seal a blocked preparation")
    report = publication.validation
    return PreparedRelease(
        id=publication.id,
        scope=publication.scope,
        candidate=portable_candidate(publication.candidate),
        reference_pack=publication.reference_pack,
        ready=publication.ready,
        policy_fingerprint=publication.policy_fingerprint,
        prepared_at=publication.prepared_at,
        allow_reviewed_nonblocking_questions=publication.allow_reviewed_nonblocking_questions,
        comparison_base=publication.comparison_base,
        requires_host_assertion=publication.requires_host_assertion,
        validation=ValidationReceipt(
            id=report.id,
            scope=report.scope,
            candidate_id=report.candidate_id,
            candidate_hash=report.candidate_hash,
            validator_fingerprint=report.validator_fingerprint,
            semantic_fingerprints=tuple(report.semantic_fingerprints),
            acceptance=tuple(
                AcceptanceObservation(
                    definition_id=r.definition_id,
                    candidate_hash=r.candidate_hash,
                    evaluator_fingerprint=r.evaluator_fingerprint,
                    outcome=r.outcome,
                )
                for r in sorted(report.acceptance, key=lambda a: a.definition_id.value)
            ),
            passed=publication.ready,
        ),
    )


def prepared_digest(publication: PreparedPublication) -> ContentHash:
    """Keep the supplied host assertion and the independently decoded receipt aligned."""
    return preparation_digest(prepared_release(publication))


def restored_candidate(bundle: DomainModelBundle) -> Candidate:
    """Compare detached releases using resolved support and their exact approved scope."""
    archived = bundle.publication.candidate
    return Candidate(
        id=archived.id,
        scope=archived.scope,
        kind=archived.kind,
        description=archived.description,
        workspace_revision=archived.workspace_revision,
        review_snapshot_version=archived.review_snapshot_version,
        review_snapshot_hash=archived.review_snapshot_hash,
        content_hash=archived.content_hash,
        reference_pack=archived.reference_pack,
        baseline=archived.baseline,
        dependencies=archived.dependencies,
        dependency_bundles=archived.dependency_bundles,
        content=bundle.content,
        decision_summaries=archived.decision_summaries,
        discovery_scopes=archived.discovery_scopes,
        nonblocking_questions=archived.nonblocking_questions,
    )
