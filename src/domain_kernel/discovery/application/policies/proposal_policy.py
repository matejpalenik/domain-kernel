"""Pure whole-response validation against a frozen SDK-owned inventory."""

from __future__ import annotations

from typing import TYPE_CHECKING

from domain_kernel.discovery.application.policies.proposal_constraint_policy import (
    ProposalConstraintPolicy,
)
from domain_kernel.discovery.application.policies.proposal_evidence_policy import (
    ProposalEvidencePolicy,
)
from domain_kernel.discovery.application.policies.proposal_graph_policy import ProposalGraphPolicy
from domain_kernel.discovery.application.policies.proposal_snapshot_policy import (
    ProposalSnapshotPolicy,
)
from domain_kernel.discovery.application.policies.question_accounting_policy import (
    QuestionAccountingPolicy,
)
from domain_kernel.discovery.application.results.validated_batch import ValidatedBatch
from domain_kernel.discovery.domain.errors.proposal_validation_error import ProposalValidationError
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.validators.definition_body_validation import (
    DefinitionBodyValidation,
)

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.value_objects.issued_evidence import IssuedEvidence
    from domain_kernel.discovery.domain.value_objects.proposal_batch import ProposalBatch
    from domain_kernel.discovery.domain.value_objects.proposal_scope import ProposalScope
    from domain_kernel.sources.domain.models import Evidence


class ProposalPolicy:
    """Refuse the entire response on the first invalid position."""

    @staticmethod
    def validate(
        *,
        scope: ProposalScope,
        batch: ProposalBatch,
        issued: tuple[IssuedEvidence, ...],
        evidence: tuple[Evidence, ...],
    ) -> ValidatedBatch:
        """Resolve the complete detached batch without I/O or identity allocation."""
        scope.descriptor.require_compatible()
        result = ProposalSnapshotPolicy(limits=scope.limits).snapshot(batch=batch)
        ProposalPolicy._header(scope=scope, batch=result)
        keys: set[str] = set()
        for index, p in enumerate(result.proposals):
            DefinitionBodyValidation.require_definition_body(body=p.content.body)
            if not p.key.strip() or p.key.strip() != p.key or p.key in keys:
                raise ProposalValidationError(
                    issue=Issue(
                        code="duplicate_key",
                        path=("proposals", index, "key"),
                        message="Supply a distinct nonblank proposal key.",
                    )
                )
            keys.add(p.key)
            if p.content.body.kind not in scope.descriptor.kinds:
                raise ProposalValidationError(
                    issue=Issue(
                        code="undeclared_kind",
                        path=("proposals", index, "content", "body"),
                        message="Use only a declared definition kind.",
                    )
                )
            if p.content.schema_origins or any(not item.strip() for item in p.content.aliases):
                raise ProposalValidationError(
                    issue=Issue(
                        code="invalid_content",
                        path=("proposals", index, "content"),
                        message="Supply nonblank aliases and leave schema attribution to the SDK.",
                    )
                )
        members, structure = ProposalGraphPolicy.validate(scope=scope, batch=result)
        QuestionAccountingPolicy.validate(scope=scope, batch=result)
        resolver = ProposalEvidencePolicy(scope=scope, issued=issued, evidence=evidence)
        support = tuple(
            resolver.resolve(index=i, proposal=p) for i, p in enumerate(result.proposals)
        )
        return ValidatedBatch(
            batch=result,
            support=support,
            members=members,
            reference_digest=structure,
            unsupported=ProposalConstraintPolicy.obligations(batch=result),
        )

    @staticmethod
    def _header(*, scope: ProposalScope, batch: ProposalBatch) -> None:
        """Check compatibility and optional self-reporting independently of meaning."""
        if batch.contract_major != scope.descriptor.contract_major:
            raise ProposalValidationError(
                issue=Issue(
                    code="contract_major",
                    path=("contract_major",),
                    message="Match the requested contract major.",
                )
            )
        if batch.invocation_id != scope.manifest.invocation_id:
            raise ProposalValidationError(
                issue=Issue(
                    code="foreign_invocation",
                    path=("invocation_id",),
                    message="Return only the current invocation's response.",
                )
            )
        usage = batch.reported
        if usage is not None and any(
            x is not None and x < 0
            for x in (
                usage.requests,
                usage.input_tokens,
                usage.output_tokens,
                usage.elapsed_seconds,
            )
        ):
            raise ProposalValidationError(
                issue=Issue(
                    code="invalid_usage",
                    path=("reported",),
                    message="Use nonnegative reported usage.",
                )
            )
