"""Pure acceptance, structural validation and readiness policies."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.modeling.domain.dependencies import dependency_closure, dependency_definitions
from domain_kernel.modeling.domain.enums.definition_origin import DefinitionOrigin
from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.modeling.domain.errors.invalid_bundle_error import InvalidBundleError
from domain_kernel.modeling.domain.snapshots import Readiness
from domain_kernel.reference_packs.domain.dispositions import (
    coverage_blockers,
    reference_context_issues,
)
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.diagnostics.issue_severity import IssueSeverity
from domain_kernel.shared.domain.enums.evidence_basis import EvidenceBasis
from domain_kernel.shared.domain.enums.source_disposition import SourceDisposition
from domain_kernel.shared.domain.policies.shape_graph_validation_policy import (
    ShapeGraphValidationPolicy,
)

if TYPE_CHECKING:
    from domain_kernel.modeling.domain.snapshots import (
        Candidate,
        PublicationRules,
        ReviewSnapshot,
        ValidationReport,
    )
    from domain_kernel.reference_packs.domain.packs import ReferencePack
    from domain_kernel.shared.domain.value_objects.acceptance_check_result import (
        AcceptanceCheckResult,
    )

from domain_kernel.modeling.domain.acceptance import (
    VALIDATOR_FINGERPRINT,
    AcceptancePolicy,
    validator_fingerprint,
)

__all__ = [
    "VALIDATOR_FINGERPRINT",
    "ModelAcceptanceEvaluator",
    "ModelInvariantValidator",
    "ModelReadinessEvaluator",
    "validator_fingerprint",
]


class ModelAcceptanceEvaluator(AcceptancePolicy):
    """Evaluate bounded predicates on an exact captured candidate."""

    def evaluate(self, *, candidate: Candidate) -> tuple[AcceptanceCheckResult, ...]:
        """Return one result per active local check."""
        return self.evaluate_definitions(
            definitions=candidate.content.definitions, candidate_hash=candidate.content_hash
        )


class ModelInvariantValidator:
    """Validate captured structure, evidence and reference closure independently."""

    def validate(
        self, *, candidate: Candidate, reference_pack: ReferencePack | None
    ) -> tuple[Issue, ...]:
        """Return explicit diagnostics for the supplied model state."""
        active = candidate.content.definitions
        retired = candidate.content.retired_definitions
        try:
            dependency_index = dependency_definitions(
                scope=candidate.scope,
                bundles=candidate.dependency_bundles,
            )
        except InvalidBundleError as error:
            return tuple(error.issues)
        issues = list(
            ShapeGraphValidationPolicy.validate_model_shapes(
                scope=candidate.scope,
                definitions=(*active, *retired),
                dependencies=dependency_index,
                ontologies=(
                    *(() if reference_pack is None else reference_pack.ontologies),
                    *(
                        closure
                        for archive in dependency_closure(
                            scope=candidate.scope, bundles=candidate.dependency_bundles
                        )
                        if archive.publication.reference_pack is not None
                        for closure in archive.publication.reference_pack.ontologies
                    ),
                ),
            )
        )
        if not active:
            issues.append(
                Issue(
                    code="model_empty",
                    path=("definitions",),
                    message="Review at least one active definition",
                )
            )
        if any(value.status is not DefinitionStatus.APPROVED for value in active) or any(
            value.status is not DefinitionStatus.RETIRED for value in retired
        ):
            issues.append(
                Issue(
                    code="invalid_definition_status",
                    path=("definitions",),
                    message="Materialize active definitions and tombstones in separate inventories",
                )
            )
        if len({value.name for value in (*active, *retired)}) != len(active) + len(retired):
            issues.append(
                Issue(
                    code="duplicate_definition_name",
                    path=("definitions",),
                    message="Keep lookup names unique",
                )
            )
        lineage = [
            item.baseline_definition_id
            for item in (*active, *retired)
            if item.baseline_definition_id is not None
        ]
        baseline = candidate.baseline
        if (
            (baseline is None and lineage)
            or (
                baseline is not None
                and (
                    baseline.scope == candidate.scope
                    or baseline.scope.project_id != candidate.scope.project_id
                )
            )
            or len(set(lineage)) != len(lineage)
            or any(
                (item.origin is DefinitionOrigin.BASELINE)
                != (item.baseline_definition_id is not None)
                for item in (*active, *retired)
            )
        ):
            issues.append(
                Issue(
                    code="invalid_baseline_lineage",
                    path=("baseline",),
                    message="Retain one local correspondence per direct baseline definition.",
                ),
            )
        issues.extend(reference_context_issues(candidate=candidate, pack=reference_pack))
        issues.extend(
            Issue(
                code="source_alignment_stale",
                path=("source_alignments", item.proposal_id.value),
                message="Review the source occurrence against the current definition revision.",
            )
            for item in candidate.content.source_alignments
            if item.disposition is SourceDisposition.STALE
        )
        issues.extend(candidate.publication_issues)
        for value in (item for item in active if item.support is None):
            if value.basis is EvidenceBasis.DOCUMENTED:
                issues.append(
                    Issue(
                        code="evidence_unavailable",
                        path=("definitions", value.id.value),
                        message="Capture exact source evidence for the documented meaning",
                    )
                )
            elif value.basis is EvidenceBasis.STATEMENT:
                issues.append(
                    Issue(
                        code="confirmation_unavailable",
                        path=("definitions", value.id.value),
                        message="Capture the attributed confirmation for the statement",
                    )
                )
        return tuple(issues)


class ModelReadinessEvaluator:
    """Decide readiness from explicit captured values."""

    def __init__(self, *, validator_fingerprint: str = VALIDATOR_FINGERPRINT) -> None:
        """Bind the configured validator identity for this preparation."""
        self._validator_fingerprint: str = validator_fingerprint

    def evaluate(
        self,
        *,
        candidate: Candidate,
        validation: ValidationReport,
        reference_pack: ReferencePack | None,
        review: ReviewSnapshot,
        rules: PublicationRules,
    ) -> Readiness:
        """Keep required failures, review gaps and policy visible."""
        checks, acceptance_blockers = AcceptancePolicy.evaluate_acceptance(
            definitions=candidate.content.definitions,
            results=validation.acceptance,
            candidate_hash=candidate.content_hash,
        )
        blockers = [issue for issue in validation.issues if issue.severity is IssueSeverity.ERROR]
        blockers.extend(acceptance_blockers)
        blockers.extend(coverage_blockers(candidate=candidate, pack=reference_pack))
        if not ModelReadinessEvaluator._matching_snapshot(
            candidate=candidate,
            report=validation,
            review=review,
            validator_fingerprint=self._validator_fingerprint,
        ):
            blockers.append(
                Issue(
                    code="snapshot_mismatch",
                    path=("candidate",),
                    message="Validate the exact captured workspace",
                )
            )
        if review.pending_required:
            blockers.append(
                Issue(
                    code="required_review_pending",
                    path=("review",),
                    message="Resolve the remaining required review cases",
                )
            )
        if review.questions and not rules.allow_reviewed_nonblocking_questions:
            blockers.append(
                Issue(
                    code="optional_questions_disallowed",
                    path=("review", "questions"),
                    message="Resolve the optional questions required by this publication policy",
                )
            )
        return Readiness(
            scope=candidate.scope,
            candidate_id=candidate.id,
            candidate_hash=candidate.content_hash,
            ready=not blockers,
            blockers=blockers,
            checks=checks,
            nonblocking_questions=review.questions
            if rules.allow_reviewed_nonblocking_questions
            else (),
        )

    @staticmethod
    def _matching_snapshot(
        *,
        candidate: Candidate,
        report: ValidationReport,
        review: ReviewSnapshot,
        validator_fingerprint: str,
    ) -> bool:
        """Check that the validation report and review match the exact candidate."""
        return (
            report.scope == candidate.scope == review.scope
            and report.candidate_id == candidate.id
            and report.candidate_hash == candidate.content_hash
            and report.reference_pack == candidate.reference_pack
            and report.validator_fingerprint == validator_fingerprint
            and review.version == candidate.review_snapshot_version
            and review.content_hash == candidate.review_snapshot_hash
            and review.decisions == candidate.decisions
            and review.questions == candidate.nonblocking_questions
        )
