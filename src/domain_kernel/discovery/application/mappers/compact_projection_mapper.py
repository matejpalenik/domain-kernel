"""Convert admitted rows and evidence into the persisted discovery outcome."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.mappers.schema_proposal_mapper import SchemaProposalMapper
from domain_kernel.discovery.application.policies.evidence.record_link_policy import (
    RecordLinkPolicy,
)
from domain_kernel.discovery.application.schemas.compact.relationship import _Relationship
from domain_kernel.discovery.application.schemas.model.candidate_schema import CandidateSchema
from domain_kernel.discovery.application.schemas.model.clarification import Clarification
from domain_kernel.discovery.application.schemas.model.concept import Concept
from domain_kernel.discovery.application.schemas.model.relationship import Relationship
from domain_kernel.discovery.domain.value_objects.binding_witness import BindingWitness
from domain_kernel.discovery.domain.value_objects.schema_observation import SchemaObservation
from domain_kernel.discovery.domain.value_objects.schema_review_evidence import SchemaReviewEvidence

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.results.model_response import ModelResponse
    from domain_kernel.discovery.application.schemas.compact.concept import _Concept
    from domain_kernel.discovery.application.schemas.compact.draft import _Draft
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft


@final
class CompactProjectionMapper:
    """Convert admitted rows and evidence into the persisted discovery outcome."""

    @staticmethod
    def binding_audit(*, draft: _Draft, trace: dict[str, object] | None) -> dict[str, object]:
        """Record recovered evidence spans and role bindings for the accepted draft."""
        if trace is None:
            return {}

        return {
            "binding_recovery": trace,
            "evidence_spans": {
                row.name: {
                    "witnesses": [span.receipt() for span in verified.witnesses],
                    "record_binding": verified.roles.model_dump()
                    if verified.roles is not None
                    else None,
                }
                for row in draft.entries()
                if (verified := row.verified) is not None
            },
        }

    @staticmethod
    def _observation(*, row: _Concept, inputs: tuple[InferenceInput, ...]) -> SchemaObservation:
        """Capture a proposal's meaning, source witnesses and exact record binding."""
        relationship = row if isinstance(row, _Relationship) else None
        return SchemaObservation(
            id=row.name,
            kind="relationship" if relationship is not None else "concept",
            meaning=row.meaning,
            source_role=relationship.source if relationship is not None else None,
            target_role=relationship.target if relationship is not None else None,
            modality=row.modality,
            applicability=row.applicability,
            qualifiers=tuple(row.qualifiers),
            witnesses=tuple(
                dict.fromkeys(
                    BindingWitness(evidence=e, quote=w.quote)
                    for w in row.witnesses
                    for e in inputs[w.citation - 1].evidence
                )
            ),
            record_binding=row.verified.record
            if row.verified is not None
            else RecordLinkPolicy.bind(link=relationship.record_binding, inputs=inputs)
            if relationship is not None and relationship.record_binding is not None
            else None,
        )

    @staticmethod
    def _as_concept(*, row: _Concept) -> Concept:
        """Convert a concept proposal to the schema materializer's input."""
        return Concept(
            name=row.name,
            display_name=row.display_name,
            meaning=row.meaning,
            citations=list(dict.fromkeys(w.citation for w in row.witnesses)),
        )

    @staticmethod
    def _materialize(
        *,
        draft: DiscoveryDraft,
        candidate: _Draft,
        inputs: tuple[InferenceInput, ...],
        rationale: str,
        label_flags: dict[str, str],
    ) -> DiscoveryDraft:
        """Produce the grounded discovery draft with its per-proposal review evidence."""
        typed = CandidateSchema(
            concepts=[CompactProjectionMapper._as_concept(row=row) for row in candidate.concepts],
            relationships=[
                Relationship(
                    name=row.name,
                    display_name=row.display_name,
                    meaning=row.meaning,
                    citations=list(dict.fromkeys(w.citation for w in row.witnesses)),
                    source=row.source,
                    target=row.target,
                )
                for row in candidate.relationships
            ],
            questions=[
                Clarification(
                    text=row.text, citations=list(dict.fromkeys(w.citation for w in row.witnesses))
                )
                for row in candidate.questions
            ],
        )
        result = SchemaProposalMapper.from_schema(
            draft=draft,
            candidate=typed,
            inputs=inputs,
        )
        rows = {row.name: row for row in (*candidate.concepts, *candidate.relationships)}
        observations = {
            name: CompactProjectionMapper._observation(row=row, inputs=inputs)
            for name, row in rows.items()
        }
        options = draft.prompt.schema_options
        if options is None:
            raise InferenceError(message="Capture schema options for compact discovery.")

        return replace(
            result,
            schema_observations=tuple(observations.values()),
            proposals=tuple(
                replace(
                    proposal,
                    schema_review=SchemaReviewEvidence(
                        questions=tuple(
                            q
                            for q in options.competency_questions
                            if q.id in rows[proposal.definition.name].question_ids
                        ),
                        observations=(observations[proposal.definition.name],),
                        source_context=tuple(
                            ctx
                            for ctx in options.source_context
                            if any(e.source == ctx.revision for e in proposal.evidence)
                        ),
                        as_of=options.as_of,
                        rationale=f"{rationale} Relationship label needs review: {flag}"
                        if (flag := label_flags.get(proposal.definition.name)) is not None
                        else rationale,
                    ),
                )
                for proposal in result.proposals
            ),
        )

    @staticmethod
    def finish(  # noqa: PLR0913 - Materialize the graph and the inference receipt together.
        *,
        draft: DiscoveryDraft,
        candidate: _Draft,
        inputs: tuple[InferenceInput, ...],
        receipts: list[ModelResponse],
        receipt: dict[str, object],
        label_flags: dict[str, str],
        rationale: str,
    ) -> DiscoveryDraft:
        """Materialize the accepted draft and attach provider usage and review evidence."""
        provenance = replace(
            draft.provenance,
            provider_model_id=receipts[0].model_id,
            provider_request_id=receipts[0].provider_request_id,
            provider_endpoint=receipts[0].provider_endpoint,
            input_tokens=sum(row.input_tokens or 0 for row in receipts),
            output_tokens=sum(row.output_tokens or 0 for row in receipts),
        )
        return CompactProjectionMapper._materialize(
            draft=replace(draft, provenance=provenance, schema_review_receipt=json.dumps(receipt)),
            candidate=candidate,
            inputs=inputs,
            rationale=rationale,
            label_flags=label_flags,
        )
