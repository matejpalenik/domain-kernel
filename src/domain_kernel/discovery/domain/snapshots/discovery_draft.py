"""Discovery discovery draft."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
from domain_kernel.discovery.domain.snapshots.proposal import Proposal
from domain_kernel.discovery.domain.value_objects.discovery_coverage import DiscoveryCoverage
from domain_kernel.discovery.domain.value_objects.discovery_prompt import DiscoveryPrompt
from domain_kernel.discovery.domain.value_objects.extraction_provenance import ExtractionProvenance
from domain_kernel.discovery.domain.value_objects.held_relationship import HeldRelationship
from domain_kernel.discovery.domain.value_objects.interpretation_context import (
    InterpretationContext,
)
from domain_kernel.discovery.domain.value_objects.relationship_binding import RelationshipBinding
from domain_kernel.discovery.domain.value_objects.schema_mapping_hint import SchemaMappingHint
from domain_kernel.discovery.domain.value_objects.schema_observation import SchemaObservation
from domain_kernel.review.domain.questions import Question
from domain_kernel.shared.domain.value_objects.model_scope import ModelScope
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.domain.models import SourceRevision

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True, kw_only=True)
class DiscoveryDraft:
    """The complete typed extraction result before reconciliation or review."""

    id: DiscoveryDraftId
    scope: ModelScope
    run_id: DiscoveryRunId
    context: InterpretationContext
    source_revisions: Sequence[SourceRevision]
    proposals: Sequence[Proposal]
    prompt: DiscoveryPrompt
    processing_fingerprint: str
    provenance: ExtractionProvenance
    relationship_bindings: Sequence[RelationshipBinding] = ()
    held_relationships: Sequence[HeldRelationship] = ()
    coverage: tuple[DiscoveryCoverage, ...] = ()
    schema_questions: tuple[Question, ...] = ()
    schema_modeled: bool = False
    schema_observations: tuple[SchemaObservation, ...] = ()
    schema_mappings: tuple[SchemaMappingHint, ...] = ()
    schema_review_receipt: str | None = None

    def __post_init__(self) -> None:
        """Bind returned proposals to the exact requested corpus and model scope."""
        RuntimeTypeValidation.require_exact(
            value=self.id, expected=DiscoveryDraftId, field="Draft identity"
        )
        RuntimeTypeValidation.require_exact(
            value=self.scope, expected=ModelScope, field="Draft scope"
        )
        RuntimeTypeValidation.require_exact(
            value=self.run_id, expected=DiscoveryRunId, field="Extraction identity"
        )
        RuntimeTypeValidation.require_exact(
            value=self.context, expected=InterpretationContext, field="Context"
        )
        RuntimeTypeValidation.require_exact(
            value=self.prompt, expected=DiscoveryPrompt, field="Prompt"
        )
        RuntimeTypeValidation.require_exact(
            value=self.provenance, expected=ExtractionProvenance, field="Provenance"
        )
        TextValidation.require_text(
            value=self.processing_fingerprint, field="Processing fingerprint"
        )
        revisions = SequenceValidation.snapshot_sequence(
            items=self.source_revisions,
            item_type=SourceRevision,
            field="Source revisions",
        )
        proposals = SequenceValidation.snapshot_sequence(
            items=self.proposals, item_type=Proposal, field="Proposals"
        )
        if (
            self.context.scope != self.scope
            or not revisions
            or not ExtractionIntent.proposals_match(
                proposals=proposals, scope=self.scope, revisions=revisions
            )
        ):
            raise ValueError("Keep the draft bound to its original model and corpus")

        object.__setattr__(self, "source_revisions", revisions)
        object.__setattr__(self, "proposals", proposals)
        RuntimeTypeValidation.require_exact(
            value=self.schema_modeled, expected=bool, field="Schema modeling"
        )
        questions = SequenceValidation.snapshot_sequence(
            items=self.schema_questions, item_type=Question, field="Schema questions"
        )
        if any(citation.source not in revisions for q in questions for citation in q.evidence):
            raise ValueError("Keep schema questions bound to the captured source revisions.")

        object.__setattr__(self, "schema_questions", questions)
        self._check_schema_evidence(revisions=revisions, proposals=proposals)
        bindings = SequenceValidation.snapshot_sequence(
            items=self.relationship_bindings,
            item_type=RelationshipBinding,
            field="Relationship bindings",
        )
        if len({binding.claim_id for binding in bindings}) != len(bindings):
            raise ValueError("Record each relationship claim once.")

        self._check_relationship_bindings(bindings=bindings, proposals=proposals)
        object.__setattr__(self, "relationship_bindings", bindings)
        held = SequenceValidation.snapshot_sequence(
            items=self.held_relationships, item_type=HeldRelationship, field="Held relationships"
        )
        if len({claim.claim_id for claim in held}) != len(held) or any(
            witness.evidence.source not in revisions for claim in held for witness in claim.evidence
        ):
            raise ValueError(
                "Keep one held relationship per claim within the captured source revisions."
            )

        object.__setattr__(self, "held_relationships", held)
        coverage = SequenceValidation.snapshot_sequence(
            items=self.coverage, item_type=DiscoveryCoverage, field="Discovery coverage"
        )
        if len({item.source for item in coverage}) != len(coverage) or any(
            item.source not in revisions for item in coverage
        ):
            raise ValueError("Keep one discovery coverage manifest per captured source.")

        object.__setattr__(self, "coverage", coverage)

    def _check_schema_evidence(
        self, *, revisions: Sequence[SourceRevision], proposals: Sequence[Proposal]
    ) -> None:
        """Require all schema observations and mappings to refer to captured sources."""
        observations = SequenceValidation.snapshot_sequence(
            items=self.schema_observations, item_type=SchemaObservation, field="Schema observations"
        )
        mappings = SequenceValidation.snapshot_sequence(
            items=self.schema_mappings, item_type=SchemaMappingHint, field="Schema mappings"
        )
        local = {proposal.definition.id for proposal in proposals}
        if (
            len({item.id for item in observations}) != len(observations)
            or any(
                not item.witnesses
                or any(w.evidence.source not in revisions for w in item.witnesses)
                for item in observations
            )
            or any(item.definition not in local for item in mappings)
            or (mappings and self.context.reference_pack is None)
            or len({(item.definition, item.reference) for item in mappings}) != len(mappings)
        ):
            raise ValueError("Keep schema evidence and mappings within the captured draft.")

        if self.schema_review_receipt is not None:
            TextValidation.require_text(
                value=self.schema_review_receipt, field="Schema review receipt"
            )

        object.__setattr__(self, "schema_observations", observations)
        object.__setattr__(self, "schema_mappings", mappings)

    def _check_relationship_bindings(
        self, *, bindings: Sequence[RelationshipBinding], proposals: Sequence[Proposal]
    ) -> None:
        """Require verified relationship bindings to match the captured proposals."""
        if not bindings:
            return

        bodies = {
            item.definition.id: item.definition.body
            for item in proposals
            if isinstance(item.definition.body, RelationshipDefinition)
        }
        for binding in bindings:
            witnesses = (w.evidence for w in (*binding.evidence, *binding.identity_evidence))
            endpoints = (
                e.evidence
                for e in (
                    binding.source,
                    binding.target,
                    binding.previous_source,
                    binding.previous_target,
                )
                if e is not None
            )
            if any(e.source not in self.source_revisions for e in (*witnesses, *endpoints)):
                raise ValueError("Keep relationship evidence within the captured source revisions.")

            if binding.relationship_id is not None:
                body = bodies.pop(binding.relationship_id, None)
                if (
                    body is None
                    or binding.source is None
                    or binding.target is None
                    or body.source_concept_id != binding.source.definition_id
                    or body.target_concept_id != binding.target.definition_id
                ):
                    raise ValueError(
                        "Keep the issued relationship and ordered concept IDs together."
                    )

        if bodies:
            raise ValueError("Bind every emitted staged relationship.")
