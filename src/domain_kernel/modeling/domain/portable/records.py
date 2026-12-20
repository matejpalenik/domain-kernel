"""Closed portable review records. Only the decision inventory carries receipts."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from domain_kernel.discovery.domain.enums.run_status import RunStatus
from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
from domain_kernel.discovery.domain.identifiers.question_id import QuestionId
from domain_kernel.modeling.domain.enums.definition_origin import DefinitionOrigin
from domain_kernel.modeling.domain.enums.definition_status import DefinitionStatus
from domain_kernel.modeling.domain.identifiers.definition_id import DefinitionId
from domain_kernel.modeling.domain.release_values import ModelContent
from domain_kernel.reconciliation.domain.identifiers.alignment_id import AlignmentId
from domain_kernel.review.domain.identifiers.decision_id import DecisionId
from domain_kernel.review.domain.identifiers.proposal_id import ProposalId
from domain_kernel.review.domain.identifiers.review_case_id import ReviewCaseId
from domain_kernel.review.domain.scope import ScopeDisposition
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.domain.enums.evidence_basis import EvidenceBasis
from domain_kernel.shared.domain.types.definition_body import DefinitionBody
from domain_kernel.shared.domain.value_objects.definition_support import (
    AttributionException,
    AuthoredOrigin,
    ConfirmedOrigin,
    DefinitionSupport,
    Qualification,
    SourcedOrigin,
    SupportDecision,
    WitnessGroup,
)
from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.domain.value_objects.reference_disposition import ReferenceDisposition
from domain_kernel.shared.domain.value_objects.schema_origin import SchemaOrigin
from domain_kernel.shared.domain.value_objects.source_alignment import SourceAlignment
from domain_kernel.shared.domain.value_objects.terminology import Terminology
from domain_kernel.shared.identifiers.content_hash import ContentHash
from domain_kernel.sources.domain.identifiers.evidence_id import EvidenceId
from domain_kernel.sources.domain.identifiers.source_id import SourceId
from domain_kernel.sources.domain.identifiers.source_revision_id import SourceRevisionId
from domain_kernel.sources.domain.models import Evidence


@dataclass(frozen=True, kw_only=True)
class AttemptBinding:
    """Bind the reviewer to the exact terminal observation and its required proposals."""

    run_id: DiscoveryRunId
    version: int
    outcome_hash: ContentHash
    proposal_id: ProposalId
    required_proposals: tuple[ProposalId, ...]
    gap_ids: tuple[ContentHash, ...]


@dataclass(frozen=True, kw_only=True)
class DecisionSummary:
    """One retained judgment without a private change set or unrelated cases."""

    id: DecisionId
    definition_id: DefinitionId
    revision: int
    case_id: ReviewCaseId
    case_version: int
    actor: str
    at: datetime
    action: Literal[
        "accept",
        "confirm_statement",
        "retire",
        "mapped",
        "local_extension",
        "keep_nonblocking_question",
        "prior_accept",
    ]
    reason: str | None
    before: ContentHash | None
    after: ContentHash | None
    supersedes: DecisionId | None
    confirmation_evidence: tuple[EvidenceId, ...]
    attempts: tuple[AttemptBinding, ...]
    group_decision_id: DecisionId | None = field(default=None, metadata={"wire_omit_empty": True})

    def receipt(self) -> SupportDecision:
        """Restore the exact decision used in the original support binding."""
        if self.after is None or self.reason is None:
            raise ValueError("A support receipt requires selected content")
        return SupportDecision(
            id=self.id,
            case_id=self.case_id,
            case_version=self.case_version,
            actor=self.actor,
            at=self.at,
            action=self.action,
            reason=self.reason,
            before=self.before,
            after=self.after,
            supersedes=self.supersedes,
            confirmation_evidence=self.confirmation_evidence,
        )


@dataclass(frozen=True, kw_only=True)
class GroupSummary:
    """The attributable parent of exactly the released members of a coordinated decision."""

    id: DecisionId
    case_id: ReviewCaseId
    case_version: int
    actor: str
    at: datetime
    action: Literal["accept_changes"]
    member_decision_ids: tuple[DecisionId, ...]


@dataclass(frozen=True, kw_only=True)
class TerminalAttempt:
    """Record the inputs and observed outcome without source contents or failure text."""

    version: int
    status: RunStatus
    discovery_id: DiscoveryDraftId
    reconciliation_id: AlignmentId | None
    profile: str | None
    strategy: str
    instructions: ContentHash
    sources: tuple[tuple[SourceId, SourceRevisionId], ...]
    failure_codes: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class Disposition:
    """One reviewer's explanation for a relevant observation, with no excluded assertion."""

    id: ContentHash
    decision_id: DecisionId
    code: str
    disposition: ScopeDisposition
    reason: str
    excluded_proposal: ProposalId | None
    qualification: ContentHash | None
    question_id: QuestionId | None
    prior_witnesses: tuple[EvidenceId, ...] = field(default=(), metadata={"wire_omit_empty": True})


@dataclass(frozen=True, kw_only=True)
class ContributingScope:
    """The precise union of the attempts and subjects retained for one run."""

    run_id: DiscoveryRunId
    attempts: tuple[TerminalAttempt, ...]
    retained: tuple[tuple[DefinitionId, int], ...]
    proposals: tuple[ProposalId, ...]
    gaps: tuple[Disposition, ...]


@dataclass(frozen=True, kw_only=True)
class ReviewedSupport:
    """Persist only references to the ordered confirmation and acceptance receipts."""

    scope: ModelScope
    definition_id: DefinitionId
    revision: int
    origin: AuthoredOrigin | SourcedOrigin | ConfirmedOrigin
    qualifications: tuple[Qualification, ...]
    evidence: tuple[WitnessGroup, ...]
    exceptions: tuple[AttributionException, ...]
    content_digest: ContentHash
    binding_digest: ContentHash
    decision_ids: tuple[DecisionId, ...]

    def resolve(self, *, index: dict[DecisionId, DecisionSummary]) -> DefinitionSupport:
        """Resolve current receipts in semantic order through the #79 constructors."""
        return DefinitionSupport(
            scope=self.scope,
            definition_id=self.definition_id,
            revision=self.revision,
            origin=self.origin,
            qualifications=self.qualifications,
            evidence=self.evidence,
            exceptions=self.exceptions,
            content_digest=self.content_digest,
            binding_digest=self.binding_digest,
            decisions=tuple(index[key].receipt() for key in self.decision_ids),
        )


@dataclass(frozen=True, kw_only=True)
class RetainedRevision:
    """Wire inventory for a definition. Private revision notes have no portable field."""

    id: DefinitionId
    scope: ModelScope
    revision: int
    name: str
    display_name: str
    meaning: str
    body: DefinitionBody
    aliases: tuple[str, ...]
    terminology: Terminology
    origin: DefinitionOrigin
    status: DefinitionStatus
    basis: EvidenceBasis
    decision_ids: tuple[DecisionId, ...]
    baseline_definition_id: DefinitionId | None
    replacement_ids: tuple[DefinitionId, ...]
    schema_origins: tuple[SchemaOrigin, ...]
    support: ReviewedSupport
    evidence: tuple[Evidence, ...]

    def resolve(self, *, index: dict[DecisionId, DecisionSummary]) -> Definition:
        """Check evidence, selectors, meaning, approval and retired history together."""
        return Definition(
            id=self.id,
            scope=self.scope,
            revision=self.revision,
            name=self.name,
            display_name=self.display_name,
            meaning=self.meaning,
            body=self.body,
            aliases=self.aliases,
            terminology=self.terminology,
            origin=self.origin,
            status=self.status,
            basis=self.basis,
            decision_ids=self.decision_ids,
            baseline_definition_id=self.baseline_definition_id,
            replacement_ids=self.replacement_ids,
            schema_origins=self.schema_origins,
            support=self.support.resolve(index=index),
            evidence=self.evidence,
        )


@dataclass(frozen=True, kw_only=True)
class RetainedContent:
    """Closed revision inventory without private edit or proposal history."""

    definitions: tuple[RetainedRevision, ...]
    retired_definitions: tuple[RetainedRevision, ...]
    source_alignments: tuple[SourceAlignment, ...]
    reference_dispositions: tuple[ReferenceDisposition, ...]

    def resolve(self, *, index: dict[DecisionId, DecisionSummary]) -> ModelContent:
        """Materialize the same detached values used by the rest of the SDK."""
        return ModelContent(
            definitions=tuple(d.resolve(index=index) for d in self.definitions),
            retired_definitions=tuple(d.resolve(index=index) for d in self.retired_definitions),
            source_alignments=self.source_alignments,
            reference_dispositions=self.reference_dispositions,
        )
