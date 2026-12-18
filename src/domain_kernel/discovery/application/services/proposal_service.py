"""Validate the one response captured from an already authorized invocation."""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.errors.invalid_witness_error import InvalidWitnessError
from domain_kernel.discovery.application.policies.proposal_context_policy import (
    ProposalContextPolicy,
)
from domain_kernel.discovery.application.policies.proposal_evidence_policy import (
    ProposalEvidencePolicy,
)
from domain_kernel.discovery.application.policies.proposal_policy import ProposalPolicy
from domain_kernel.discovery.application.policies.proposal_snapshot_policy import (
    ProposalSnapshotPolicy,
)
from domain_kernel.discovery.application.results.captured_proposals import CapturedProposals
from domain_kernel.discovery.application.services.seal_evidence_service import (
    MAX_REFERENCES,
    SealEvidenceService,
)
from domain_kernel.discovery.application.value_objects.proposal_authority import ProposalAuthority
from domain_kernel.discovery.domain.enums.evidence_read_reason import EvidenceReadReason
from domain_kernel.discovery.domain.errors.evidence_read_error import EvidenceReadError
from domain_kernel.discovery.domain.errors.proposal_validation_error import ProposalValidationError
from domain_kernel.discovery.domain.value_objects.pipeline_descriptor import PipelineDescriptor
from domain_kernel.discovery.domain.value_objects.record_claim import RecordClaim
from domain_kernel.shared.diagnostics.issue import Issue
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.value_objects.attribution_selector import digest
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.sources.application.file_parsing import run_parser

if TYPE_CHECKING:
    from domain_kernel.discovery.application.results.validated_batch import ValidatedBatch
    from domain_kernel.discovery.application.services.read_evidence_service import (
        ReadEvidenceService,
    )
    from domain_kernel.discovery.application.value_objects.witness_claim import WitnessClaim
    from domain_kernel.discovery.domain.value_objects.evidence_receipt import EvidenceReceipt
    from domain_kernel.discovery.domain.value_objects.proposal_batch import ProposalBatch
    from domain_kernel.discovery.domain.value_objects.proposal_scope import ProposalScope
    from domain_kernel.sources.domain.models import Evidence


@final
class ProposalService:
    """Own evidence capture separately from detached structural validation."""

    def __init__(self, *, reader: ReadEvidenceService, scope: ProposalScope) -> None:
        """Attach the SDK owner to its existing live reader before strategy entry."""
        if type(scope.descriptor) is not PipelineDescriptor:
            raise TypeError("Supply the exact pipeline descriptor.")
        scope.descriptor.require_compatible()
        current = reader.freeze().context
        if reader.manifest != scope.manifest or current.run_id != scope.manifest.run_id:
            raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_MISMATCH)
        for item in scope.context.definitions:
            ref = item.reference
            if isinstance(ref, PinnedDefinitionReference) and (
                ref.model.scope == current.scope
                or ref.model.scope.project_id != current.scope.project_id
            ):
                raise ProposalValidationError(
                    issue=Issue(
                        code="invalid_dependency",
                        path=("context",),
                        message="Use a pinned dependency from another model in this project.",
                    )
                )
        _ = ProposalContextPolicy.project(scope=scope)
        self.reader = reader
        self.scope = scope
        self._commitment = digest(scope)
        self.captured: CapturedProposals | None = None
        self.receipt: EvidenceReceipt | None = None

    async def capture(self, *, batch: ProposalBatch) -> ValidatedBatch:
        """Revoke live access at return, including malformed output and cancellation."""
        try:
            offered = self.reader.freeze()
            citations: list[Evidence] = []
            result, sealed = await self.reader.seal_returned(
                offered=offered, prepare=partial(self._prepare, batch=batch), citations=citations
            )
        except InvalidWitnessError as error:
            raise self._invalid(batch=batch, error=error) from None
        finally:
            await self.reader.close()
        captured = CapturedProposals(
            batch=result, payload=sealed.payload, evidence=tuple(citations)
        )
        # Revalidation can invoke the blocking SHACL parser. Drain it on cancellation
        # before returning to the owner, without publishing the captured result.
        authority = ProposalAuthority(current=offered.context, authorized=True, cancelled=False)
        validated = await run_parser(
            parse=partial(
                self.revalidate,
                scope=self.scope,
                captured=captured,
                receipt=sealed.receipt,
                authority=authority,
            )
        )
        self.captured = captured
        self.receipt = sealed.receipt
        return validated

    def _prepare(
        self, *, batch: ProposalBatch
    ) -> tuple[ProposalBatch, tuple[WitnessClaim, ...], bytes]:
        """Detach, bound and encode the response without consulting the live reader."""
        result = ProposalSnapshotPolicy(limits=self.scope.limits).snapshot(batch=batch)
        if self._commitment != digest(self.scope):
            raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_MISMATCH)
        claims = ProposalEvidencePolicy.claims(batch=result)
        if len(claims) > MAX_REFERENCES:
            raise ProposalValidationError(
                issue=Issue(
                    code="proposal_limit",
                    path=("proposals",),
                    message="Reduce the total number of cited witnesses and record roles.",
                )
            )
        return result, claims, self._result(scope=self.scope, batch=result)

    @staticmethod
    def _invalid(*, batch: ProposalBatch, error: InvalidWitnessError) -> ProposalValidationError:
        """Map an expanded record-role offset back to the original proposal and citation."""
        index = error.index
        for position, proposal in enumerate(batch.proposals):
            for offset, citation in enumerate(proposal.citations):
                count = 3 if isinstance(citation.selection, RecordClaim) else 1
                if index < count:
                    return ProposalValidationError(
                        issue=Issue(
                            code=error.reason.value,
                            path=("proposals", position, "citations", offset),
                            message="Check the issued witness, exact range and record roles.",
                        )
                    )
                index -= count
        raise RuntimeError("The invalid witness index was outside the submitted batch.")

    @staticmethod
    def _result(*, scope: ProposalScope, batch: ProposalBatch) -> bytes:
        """Bind all input commitments and exact captured output, including self reports."""
        return RecordCodec.encode(value=(digest(scope), batch))

    @staticmethod
    def revalidate(
        *,
        scope: ProposalScope,
        captured: CapturedProposals,
        receipt: EvidenceReceipt,
        authority: ProposalAuthority,
    ) -> ValidatedBatch:
        """Check original correspondence and current authority without opening a reader.

        The trusted owner supplies the original receipt separately. Neither a retained
        seal nor successful structural validation permits admission or new execution.
        """
        if (
            authority.cancelled is not False
            or authority.authorized is not True
            or receipt.invocation_id != scope.manifest.invocation_id
            or receipt.manifest != scope.manifest.digest
            or receipt.request is not None
            or receipt.attempt is not None
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_MISMATCH)
        result = ProposalSnapshotPolicy(limits=scope.limits).snapshot(batch=captured.batch)
        closure = SealEvidenceService.validate_captured(
            receipt=receipt,
            payload=captured.payload,
            result=ProposalService._result(scope=scope, batch=result),
            current=authority.current,
            authorized=authority.authorized,
        )
        claims = ProposalEvidencePolicy.claims(batch=result)
        if tuple((c.witness_id, c.role) for c in claims) != tuple(
            (r.witness_id, r.role) for r in closure.references
        ):
            raise EvidenceReadError(reason=EvidenceReadReason.CORRESPONDENCE_MISMATCH)
        return ProposalPolicy.validate(
            scope=scope, batch=result, issued=closure.issued, evidence=captured.evidence
        )
