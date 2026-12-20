"""Translate extraction intent and batched draft snapshots into checkpoint rows."""

from __future__ import annotations

from dataclasses import replace
from math import ceil
from typing import TYPE_CHECKING, final
from uuid import NAMESPACE_URL, uuid5

from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
from domain_kernel.discovery.infrastructure.persistence.batched_draft import _BatchedDraft
from domain_kernel.discovery.infrastructure.persistence.proposal_batch import _ProposalBatch
from domain_kernel.discovery.infrastructure.persistence.rows.extraction_row import _ExtractionRow
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec

if TYPE_CHECKING:
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
    from domain_kernel.discovery.domain.snapshots.proposal import Proposal


@final
class ExtractionDraftMapper:
    """Translate extraction intent and batched draft snapshots into checkpoint rows."""

    @staticmethod
    def intent_row(*, intent: ExtractionIntent) -> _ExtractionRow:
        """Build the pending extraction row for the captured intent."""
        scope = intent.context.scope
        return _ExtractionRow(
            project_id=scope.project_id.value,
            model_id=scope.model_id.value,
            identity=intent.id.value,
            intent=RecordCodec.encode(value=intent),
            result=None,
        )

    @staticmethod
    def matches_intent(*, draft: DiscoveryDraft, intent: bytes) -> bool:
        """Reproduce the exact reservation from a completed draft or its batch header."""
        captured = ExtractionIntent(
            id=draft.id,
            run_id=draft.run_id,
            context=draft.context,
            source_revisions=tuple(draft.source_revisions),
            prompt=draft.prompt,
            processing_fingerprint=draft.processing_fingerprint,
        )
        return (
            draft.provenance.processing_fingerprint == draft.processing_fingerprint
            and all(
                item.provenance.processing_fingerprint == draft.processing_fingerprint
                for item in draft.proposals
            )
            and RecordCodec.encode(value=captured) == intent
        )

    @staticmethod
    def batch_row(
        *,
        parent: _ExtractionRow,
        draft_id: DiscoveryDraftId,
        ordinal: int,
        proposals: tuple[Proposal, ...],
    ) -> _ExtractionRow:
        """Build one ordered proposal batch row from its captured parent."""
        return _ExtractionRow(
            project_id=parent.project_id,
            model_id=parent.model_id,
            identity=ExtractionDraftMapper.batch_id(draft_id=draft_id, ordinal=ordinal).value,
            intent=parent.intent,
            result=RecordCodec.encode(
                value=_ProposalBatch(draft_id=draft_id, ordinal=ordinal, proposals=proposals),
                root_type=_ProposalBatch,
            ),
        )

    @staticmethod
    def encode_header(*, draft: DiscoveryDraft, batch_size: int) -> bytes:
        """Encode the draft header separately from its ordered proposal rows."""
        header = _BatchedDraft(
            draft=replace(draft, proposals=()),
            count=len(draft.proposals),
            batch_count=ceil(len(draft.proposals) / batch_size),
        )
        return RecordCodec.encode(value=header, root_type=_BatchedDraft)

    @staticmethod
    def batch_id(*, draft_id: DiscoveryDraftId, ordinal: int) -> DiscoveryDraftId:
        # Private batch records reuse the extraction table so existing workspaces can opt in.
        """Derive the existing deterministic row identity for a proposal batch."""
        return DiscoveryDraftId(
            str(uuid5(NAMESPACE_URL, f"domain-kernel:draft:{draft_id.value}:batch:{ordinal}"))
        )
