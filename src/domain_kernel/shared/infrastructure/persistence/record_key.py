"""Compare decoded records with the coordinates used to select their database rows."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
from domain_kernel.discovery.infrastructure.persistence.batched_draft import _BatchedDraft
from domain_kernel.discovery.infrastructure.persistence.mappers.extraction_draft_mapper import (
    ExtractionDraftMapper,
)
from domain_kernel.discovery.infrastructure.persistence.proposal_batch import _ProposalBatch
from domain_kernel.modeling.application.compilation_ports import CompiledSnapshot
from domain_kernel.modeling.domain.snapshot_integrity import candidate_digest, release_digest
from domain_kernel.modeling.domain.snapshots import (
    Candidate,
    DecisionRecord,
    DomainModelBundle,
    Publication,
    ReviewSnapshot,
    ValidationReport,
)
from domain_kernel.reconciliation.domain.models import Alignment
from domain_kernel.reference_packs.api.packs import ReferencePack
from domain_kernel.review.domain.models import ReviewCase, ReviewReceipt
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.domain.entities.artifact import Artifact
from domain_kernel.shared.domain.entities.definition import Definition
from domain_kernel.shared.hashing import Hashing
from domain_kernel.sources.application.capture_access import matches_profile
from domain_kernel.sources.application.manifests import SourceManifest
from domain_kernel.sources.application.statements import statement_bytes
from domain_kernel.sources.domain.models import (
    Evidence,
    IngestedSource,
    OriginalWriteIntent,
    RetainedDocument,
    RetainedExcerpt,
    Source,
    SourceProfile,
    SourceRevision,
)
from domain_kernel.sources.domain.parsed import ParsedPayload
from domain_kernel.sources.domain.parsed_codec import capture_bytes
from domain_kernel.sources.domain.statements import StatementPayload

if TYPE_CHECKING:
    from domain_kernel.shared.domain.value_objects.model_scope import ModelScope


@final
@dataclass(frozen=True, slots=True, kw_only=True)
class RecordKey:
    """The selected row, including alternate lookups and exact version guards."""

    project_id: str
    identifier: str | int
    model_id: str | None = None
    version: int | str | None = None
    related_id: str | None = None
    fingerprint: str | None = None
    peer: bytes | None = None
    revision_data: bytes | None = None

    @classmethod
    def source(
        cls, *, revision: SourceRevision, fingerprint: str | None = None, peer: bytes | None = None
    ) -> RecordKey:
        """Bind reads by project, source and exact capture digest."""
        return cls(
            project_id=revision.project_id.value,
            identifier=revision.revision_id.value,
            related_id=revision.source_id.value,
            fingerprint=fingerprint,
            peer=peer,
            revision_data=RecordCodec.encode(value=revision),
        )

    def digest(self) -> str:
        """Include every checked coordinate in cached verification, without retaining payloads."""
        return Hashing.hash_json(
            value=(
                self.project_id,
                self.model_id,
                self.identifier,
                self.version,
                self.related_id,
                self.fingerprint,
                hashlib.sha256(self.peer).hexdigest() if self.peer is not None else None,
                hashlib.sha256(self.revision_data).hexdigest()
                if self.revision_data is not None
                else None,
            )
        ).value

    def _scope(self, scope: ModelScope, /) -> bool:
        return (scope.project_id.value, scope.model_id.value) == (self.project_id, self.model_id)

    def _revision(self, revision: SourceRevision, /) -> bool:
        return (
            revision.project_id.value == self.project_id
            and revision.source_id.value == self.related_id
            and revision.revision_id.value == self.identifier
        )

    def _version(self, version: int, /) -> bool:
        return type(self.version) is int and self.version == version

    def _review(self, review: ReviewSnapshot | CompiledSnapshot, /) -> bool:
        if self.peer is None:
            return False
        candidate = RecordCodec.decode(content=self.peer, expected=Candidate)
        if not self._scope(candidate.scope) or self.identifier != candidate.id.value:
            return False
        if isinstance(review, CompiledSnapshot):
            if (
                review.candidate != candidate
                or review.reference_pack is None
                or review.reference_pack.pin != candidate.reference_pack
            ):
                return False
            snapshot = review.review
        else:
            if candidate.reference_pack is not None:
                return False
            snapshot = review
        return (
            self._scope(snapshot.scope)
            and snapshot.version == candidate.review_snapshot_version
            and snapshot.content_hash == candidate.review_snapshot_hash
            and snapshot.decisions == candidate.decisions
            and snapshot.questions == candidate.nonblocking_questions
        )

    def _intent(self, value: ExtractionIntent, /) -> bool:
        # A proposal batch copies the parent intent into its own row.
        if value.id.value == self.identifier:
            return self._scope(value.context.scope)
        if self.peer is None:
            return False
        batch = RecordCodec.decode(
            content=self.peer, expected=_ProposalBatch, root_type=_ProposalBatch
        )
        return self._batch(batch, intent=value)

    def _batch(self, batch: _ProposalBatch, /, *, intent: ExtractionIntent) -> bool:
        return (
            self._scope(intent.context.scope)
            and batch.draft_id == intent.id
            and batch.ordinal >= 0
            and bool(batch.proposals)
            and all(
                item.provenance.processing_fingerprint == intent.processing_fingerprint
                for item in batch.proposals
            )
            and ExtractionDraftMapper.batch_id(draft_id=batch.draft_id, ordinal=batch.ordinal).value
            == self.identifier
            and ExtractionIntent.proposals_match(
                proposals=batch.proposals,
                scope=intent.context.scope,
                revisions=intent.source_revisions,
            )
        )

    def _discovery(self, value: object, /) -> bool:
        if isinstance(value, DiscoveryRun):
            run = value.snapshot
            return (
                self._scope(run.scope)
                and run.id.value == self.identifier
                and self._version(run.version)
            )
        if isinstance(value, Alignment):
            return (
                self._scope(value.scope)
                and value.id.value == self.identifier
                and value.discovery_id.value == self.related_id
            )
        if isinstance(value, ExtractionIntent):
            return self._intent(value)
        if isinstance(value, _ProposalBatch):
            return self.peer is not None and self._batch(
                value, intent=RecordCodec.decode(content=self.peer, expected=ExtractionIntent)
            )
        draft = value.draft if isinstance(value, _BatchedDraft) else value
        return (
            isinstance(draft, DiscoveryDraft)
            and self._scope(draft.scope)
            and draft.id.value == self.identifier
            and self.peer is not None
            and ExtractionDraftMapper.matches_intent(draft=draft, intent=self.peer)
        )

    def _source(self, value: object, /) -> bool:
        if isinstance(value, Source):
            return (
                value.project_id.value == self.project_id
                and value.id.value == self.identifier
                and value.name == self.related_id
                and self._version(value.version)
            )
        if isinstance(value, SourceRevision):
            return self._revision(value)
        if isinstance(value, IngestedSource):
            # The profile family checks the contents. A missing profile has no
            # separate row to validate, so bind its presence to the receipt too.
            return (
                self._revision(value.revision)
                and self.revision_data == RecordCodec.encode(value=value.revision)
                and (self.peer is None) == (value.normalized_evidence_digest is None)
            )
        if isinstance(value, SourceProfile):
            return self._revision(value.source) and self._processing(value)
        if isinstance(value, RetainedDocument):
            return self._revision(value.source) and value.fingerprint == self.fingerprint
        return self._retained(value)

    def _processing(self, profile: SourceProfile, /) -> bool:
        if self.peer is None:
            return False
        capture = RecordCodec.decode(content=self.peer, expected=IngestedSource)
        return matches_profile(result=capture, profile=profile)

    def _retained(self, value: object, /) -> bool:
        if isinstance(value, RetainedExcerpt):
            value = value.evidence
        if isinstance(value, Evidence):
            return (
                value.source.project_id.value == self.project_id
                and value.id.value == self.identifier
            )
        if isinstance(value, SourceManifest):
            return value.project_id.value == self.project_id and value.id.value == self.identifier
        if isinstance(value, OriginalWriteIntent):
            # The idempotency key lives only on the owning row.
            return value.source.project_id.value == self.project_id and matches_profile(
                result=value.ingestion, profile=value.profile
            )
        if isinstance(value, ParsedPayload):
            return Hashing.hash_bytes(content=capture_bytes(payload=value)).value == self.identifier
        if isinstance(value, StatementPayload):
            return (
                Hashing.hash_bytes(content=statement_bytes(payload=value)).value == self.identifier
            )
        return False

    def _decision(self, record: DecisionRecord, /) -> bool:
        changes = record.applied_changes
        return (
            self._scope(record.scope)
            and self._scope(changes.scope)
            and (record.change_plan is None or self._scope(record.change_plan.scope))
            and all(
                self._scope(item.scope)
                for change in changes.changes
                for item in (*change.before, *change.after)
            )
        )

    def _decision_row(self, value: ReviewReceipt | DecisionRecord, /) -> bool:
        if isinstance(value, ReviewReceipt):
            if self.peer is None:
                return False
            record = RecordCodec.decode(content=self.peer, expected=DecisionRecord)
            # The decision names the inspected version. The receipt names its successor.
            if (
                value.scope != record.scope
                or value.decision_id != record.id
                or value.case_id != record.case_id
                or value.case_version != record.case_version + 1
                or value.member_decision_ids != record.member_decision_ids
                or type(value.workspace_revision) is not int
                or value.workspace_revision < 0
            ):
                return False
        else:
            record = value
        return (
            record.id.value == self.identifier
            and record.case_id.value == self.related_id
            and self._version(record.case_version)
            and self._decision(record)
        )

    def _candidate(self, candidate: Candidate, /) -> bool:
        # Imported dependencies retain their own scopes. Local content and decisions
        # belong to this candidate, even when nested in a publication or release.
        return (
            self._scope(candidate.scope)
            and all(
                self._scope(item.scope)
                for item in (*candidate.content.definitions, *candidate.content.retired_definitions)
            )
            and all(self._decision(record) for record in candidate.decisions)
            and candidate_digest(candidate=candidate) == candidate.content_hash
        )

    def _case(self, case: ReviewCase, /) -> bool:
        return (
            self._scope(case.scope)
            and self.identifier == case.id.value
            and self._version(case.version)
            and all(
                self._scope(item.scope)
                for item in (*case.definitions, *case.relationship_endpoint_definitions)
            )
            and (case.before_definition is None or self._scope(case.before_definition.scope))
            and (case.change_plan is None or self._scope(case.change_plan.scope))
            and all(
                evidence.source.project_id.value == self.project_id for evidence in case.evidence
            )
        )

    def _model(self, value: object, /) -> bool:
        if isinstance(value, Definition):
            return (
                self._scope(value.scope)
                and value.id.value == self.identifier
                and self._version(value.revision)
            )
        if isinstance(value, ReviewCase):
            return self._case(value)
        if isinstance(value, (ReviewReceipt, DecisionRecord)):
            return self._decision_row(value)
        if isinstance(value, Candidate):
            return self._candidate(value) and value.id.value == self.identifier
        if isinstance(value, (ReviewSnapshot, CompiledSnapshot)):
            return self._review(value)
        return False

    def matches(self, *, value: object) -> bool:
        """Check identifiers independently of successful canonical decoding."""
        if isinstance(value, (ValidationReport, Publication)):
            target = value.candidate.id if isinstance(value, Publication) else value.candidate_id
            return (
                self._scope(value.scope)
                and value.id.value == self.identifier
                and target.value == self.related_id
                and (isinstance(value, ValidationReport) or self._candidate(value.candidate))
            )
        if isinstance(value, DomainModelBundle):
            return (
                self._scope(value.scope)
                and value.id.value == self.identifier
                and value.version == self.version
                and value.publication.id.value == self.related_id
                and self._candidate(value.publication.candidate)
                and release_digest(
                    bundle_id=value.id,
                    version=value.version,
                    publication=value.publication,
                    approval=value.approval,
                    released_at=value.published_at,
                )
                == value.content_hash
            )
        if isinstance(value, ReferencePack):
            return (
                value.pin.key == self.related_id
                and value.pin.version == self.version
                and value.pin.content_hash.value == self.fingerprint
            )
        if isinstance(value, Artifact):
            return (
                value.project_id.value == self.project_id
                and (None if value.model_id is None else value.model_id.value) == self.model_id
                and value.store == self.related_id
                and value.provider_version == self.version
                and value.content_hash.value == self.fingerprint
            )
        return self._model(value) or self._discovery(value) or self._source(value)
