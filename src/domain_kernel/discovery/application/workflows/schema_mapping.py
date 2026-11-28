"""Shortlist sourced proposals for semantic comparison with the pinned reference pack."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import replace
from itertools import batched
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.codecs import schema_model
from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.policies.evidence import schema_evidence_policy as contract
from domain_kernel.discovery.application.requests.inference_input import InferenceInput
from domain_kernel.discovery.application.schemas.evidence.mappings import Mappings
from domain_kernel.discovery.domain.value_objects.schema_mapping_hint import SchemaMappingHint
from domain_kernel.reference_packs.domain.contracts import MappingRelation
from domain_kernel.shared.domain.value_objects.pinned_definition_reference import (
    PinnedDefinitionReference,
)
from domain_kernel.shared.domain.value_objects.relationship_definition import RelationshipDefinition

if TYPE_CHECKING:
    from domain_kernel.discovery.application.protocols.schema_stage_call import SchemaStageCall
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
    from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
    from domain_kernel.reference_packs.api.packs import ReferencePack
    from domain_kernel.reference_packs.domain.contracts import ReferenceDefinition
    from domain_kernel.shared.domain.entities.definition import Definition
    from domain_kernel.shared.domain.types.definition_reference import DefinitionReference

_WORD: re.Pattern[str] = re.compile(r"[^\W_]+")
_COMMON = frozenset(
    [
        "a",
        "an",
        "the",
        "and",
        "or",
        "to",
        "is",
        "in",
        "for",
        "by",
        "of",
        "that",
        "with",
        "its",
        "as",
        "are",
        "can",
        "be",
        "from",
    ]
)
_LIMIT = 5


class SchemaMapping:
    """Compare admitted discoveries with the captured reference catalog."""

    @staticmethod
    def _words(*, text: str) -> set[str]:
        """Normalize labels for comparison with reference-catalog names."""
        return set(_WORD.findall(text.casefold())) - _COMMON

    @staticmethod
    def _text(*, item: Definition | ReferenceDefinition) -> str:
        """Select the wording used for the reference-catalog comparison."""
        return " ".join(
            (item.name, item.meaning, *(label.text.value for label in item.terminology.labels))
        )

    @staticmethod
    def _shortlist(
        *, locals_: tuple[Definition, ...], members: tuple[ReferenceDefinition, ...]
    ) -> list[tuple[Definition, ReferenceDefinition]]:
        """Select relevant reference definitions for the captured source frame."""
        by_kind: defaultdict[str, list[int]] = defaultdict(list)
        inverted: defaultdict[tuple[str, str], list[int]] = defaultdict(list)
        for i, member in enumerate(members):
            kind = member.body.kind.value
            by_kind[kind].append(i)
            for token in SchemaMapping._words(text=SchemaMapping._text(item=member)):
                inverted[kind, token].append(i)

        result: list[tuple[Definition, ReferenceDefinition]] = []
        for item in locals_:
            kind = item.kind.value
            scores: defaultdict[int, float] = defaultdict(float)
            for token in SchemaMapping._words(text=SchemaMapping._text(item=item)):
                matches = inverted.get((kind, token), ())
                for i in matches:
                    scores[i] += 1 / len(matches)

            ranked = sorted(
                scores, key=lambda i: (-scores[i], members[i].name, members[i].id.value)
            )
            candidates = tuple(dict.fromkeys((*ranked, *by_kind[kind][:_LIMIT])))
            result.extend((item, members[i]) for i in candidates[:_LIMIT])

        return result

    @staticmethod
    def _members(*, pack: ReferencePack) -> tuple[ReferenceDefinition, ...]:
        """Resolve reference definitions from the captured pack."""
        return tuple(
            {
                item.id: item
                for item in (
                    *pack.definitions,
                    *(item for pattern in pack.patterns for item in pattern.definitions),
                )
            }.values()
        )

    @staticmethod
    async def compare(
        *,
        draft: DiscoveryDraft,
        pack: ReferencePack,
        intent: ExtractionIntent,
        call: SchemaStageCall,
        retry_cycle: int | None,
    ) -> DiscoveryDraft:
        """Save suggestions without promoting their relation to a reviewed decision."""
        locals_ = tuple(item.definition for item in draft.proposals)
        members = SchemaMapping._members(pack=pack)
        local_names = {
            item.id.value: SchemaMapping._text(item=item)
            for item in (*draft.context.approved_definitions, *locals_)
        }
        reference_names = {item.id.value: SchemaMapping._text(item=item) for item in members}
        evidence_text = {
            w.evidence: w.quote for row in draft.schema_observations for w in row.witnesses
        }
        suggestions: list[SchemaMappingHint] = []
        responses_in = responses_out = 0
        for group in batched(
            SchemaMapping._shortlist(locals_=locals_, members=members), 12, strict=False
        ):
            local_evidence = tuple(dict.fromkeys(e for item, _ in group for e in item.evidence))
            inputs = tuple(
                InferenceInput(text=evidence_text[e], evidence=(e,)) for e in local_evidence
            )
            pairs = [
                {
                    "pair": i,
                    "kind": item.kind.value,
                    "local": SchemaMapping._text(item=item),
                    "reference": SchemaMapping._text(item=target),
                    "local_direction": (
                        [
                            local_names.get(
                                SchemaMapping._identifier(value=item.body.source_concept_id)
                            ),
                            local_names.get(
                                SchemaMapping._identifier(value=item.body.target_concept_id)
                            ),
                        ]
                        if isinstance(item.body, RelationshipDefinition)
                        else None
                    ),
                    "reference_direction": (
                        [
                            reference_names.get(
                                SchemaMapping._identifier(value=target.body.source_concept_id)
                            ),
                            reference_names.get(
                                SchemaMapping._identifier(value=target.body.target_concept_id)
                            ),
                        ]
                        if isinstance(target.body, RelationshipDefinition)
                        else None
                    ),
                }
                for i, (item, target) in enumerate(group, 1)
            ]
            frame: dict[str, object] = {"scope": draft.context.model_description, "pairs": pairs}
            if retry_cycle is not None:
                frame["mapping_retry_cycle"] = retry_cycle

            response = await call(
                intent=intent,
                stage=contract.MAPPING_STAGE,
                instructions=contract.MAPPING,
                schema=schema_model.SchemaModel.response_schema(model=Mappings),
                inputs=inputs,
                context_json=json.dumps(frame),
            )
            responses_in += response.input_tokens or 0
            responses_out += response.output_tokens or 0
            reviewed = schema_model.SchemaModel.parse(model=Mappings, payload=response.output_json)
            seen: set[int] = set()
            for hint in reviewed.suggestions:
                if hint.pair in seen or hint.pair > len(group) or not hint.reason.strip():
                    raise InferenceError(
                        message="Compare only unique, shortlisted reference pairs."
                    )

                seen.add(hint.pair)
                item, target = group[hint.pair - 1]
                suggestions.append(
                    SchemaMappingHint(
                        definition=item.id,
                        reference=target.id,
                        relation=MappingRelation(hint.relation),
                        reason=hint.reason,
                    )
                )

        return replace(
            draft,
            schema_mappings=tuple(suggestions),
            provenance=replace(
                draft.provenance,
                input_tokens=(draft.provenance.input_tokens or 0) + responses_in,
                output_tokens=(draft.provenance.output_tokens or 0) + responses_out,
            ),
        )

    @staticmethod
    def _identifier(*, value: DefinitionReference) -> str:
        """Derive a stable identity for the comparison candidate."""
        return (
            value.definition_id.value
            if isinstance(value, PinnedDefinitionReference)
            else value.value
        )
