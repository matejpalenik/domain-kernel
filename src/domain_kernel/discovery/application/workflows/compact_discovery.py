"""Ground a reusable draft and review it against the original questions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.discovery.application.mappers.compact_projection_mapper import (
    CompactProjectionMapper,
)
from domain_kernel.discovery.application.mappers.schema_context_mapper import SchemaContextMapper
from domain_kernel.discovery.application.policies.evidence.compact_passages_policy import (
    CompactPassagesPolicy,
)
from domain_kernel.discovery.application.schemas.compact.draft import _Draft
from domain_kernel.discovery.application.schemas.compact.orientation import _Orientation
from domain_kernel.discovery.application.schemas.compact.plan import _Plan
from domain_kernel.discovery.application.schemas.compact.span_draft import _SpanDraft
from domain_kernel.discovery.application.schemas.compact.vocabulary import _Vocabulary
from domain_kernel.discovery.application.state.span_bindings import _SpanBindings
from domain_kernel.discovery.application.value_objects.inventory import Inventory
from domain_kernel.discovery.application.workflows.compact_review import CompactReview
from domain_kernel.discovery.application.workflows.compact_stage_runner import CompactStageRunner
from domain_kernel.discovery.domain.policies.schema_discovery_policy import SchemaDiscoveryPolicy
from domain_kernel.shared.domain.value_objects.concept_definition import ConceptDefinition
from domain_kernel.shared.errors.resource_limit_error import ResourceLimitError
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from domain_kernel.discovery.application.protocols.schema_stage_call import SchemaStageCall
    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.results.model_response import ModelResponse
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
    from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent


_SHORT_BYTES = 48_000

_RETRIEVAL_BYTES = 112_000

_ORIENTATION = PromptLoader.read(name="compact/orientation.md", suffix="\n")


_WHOLE_DRAFT_BYTES = 48_000


@dataclass(kw_only=True)
class CompactDiscovery:
    """Ground a reusable draft and review it against the original questions."""

    call: SchemaStageCall
    maximum: int
    max_input_bytes: int
    attempts: int

    @property
    def runner(self) -> CompactStageRunner:
        """The provider dispatch policy for the current captured draft."""
        return CompactStageRunner(call=self.call, attempts=self.attempts)

    @property
    def evidence_budget(self) -> int:
        """The maximum evidence bytes available to a compact draft or review window."""
        return min(_RETRIEVAL_BYTES, self.max_input_bytes // 3)

    async def _draft_window(
        self,
        *,
        intent: ExtractionIntent,
        inputs: tuple[InferenceInput, ...],
        frame: dict[str, object],
        questions: dict[str, str],
        receipts: list[ModelResponse],
    ) -> tuple[int, ...]:
        """Choose the evidence frame and retain the orientation and retrieval decisions."""
        if sum(len(item.text.encode()) for item in inputs) <= min(
            _SHORT_BYTES, self.max_input_bytes // 3
        ):
            return tuple(range(len(inputs)))

        overview = await self.runner.run(
            intent=intent,
            stage=SchemaDiscoveryPolicy.COMPACT_ORIENTATION_STAGE,
            policy=_ORIENTATION,
            model=_Orientation,
            inputs=inputs,
            frame=frame,
            receipts=receipts,
            validate=lambda value: CompactDiscovery._check_orientation(
                orientation=value, questions=set(questions), count=len(inputs)
            ),
        )
        plan = _Plan(focus=overview.focus)
        selected = CompactDiscovery._retrieve(
            inputs=inputs,
            questions=questions,
            plan=plan,
            budget=min(self.evidence_budget, _WHOLE_DRAFT_BYTES),
        )
        frame["question_plan"] = plan.model_dump()
        frame["vocabulary"] = CompactDiscovery._selected_vocabulary(
            vocabulary=_Vocabulary(entries=overview.entries), selected=selected
        )

        return selected

    async def _read_draft(  # noqa: PLR0913 - Connect planning with the binding frame.
        self,
        *,
        intent: ExtractionIntent,
        inputs: tuple[InferenceInput, ...],
        frame: dict[str, object],
        selected: tuple[int, ...],
        questions: set[str],
        approved: set[str],
        receipts: list[ModelResponse],
    ) -> tuple[_Draft, dict[str, object]]:
        """Draft from the issued window and admit only connected evidence-bound rows."""
        inventory = Inventory.issue(corpus=inputs, selected=selected)
        raw = await self.runner.run(
            intent=intent,
            stage=SchemaDiscoveryPolicy.COMPACT_DRAFT_STAGE,
            policy=PromptLoader.render(
                name="compact/draft.md",
                values={"addresses": PromptLoader.read(name="compact/addresses.md", suffix="\n")},
                suffix="\n",
            ),
            model=_SpanDraft,
            inputs=inventory.inputs,
            frame={**frame, "original_passages": [i + 1 for i in selected]},
            receipts=receipts,
            validate=lambda value: CompactDiscovery._check_compact_draft(
                draft=value, maximum=self.maximum
            ),
        )
        bindings = _SpanBindings.collect(raw=raw, inventory=inventory, questions=questions)
        rejected = bindings.rejections(approved=approved)

        return (
            _Draft.connected(
                candidate=_Draft.from_entries(entries=bindings.bound.values()), approved=approved
            ),
            {"before": rejected, "unresolved": rejected, "offered": [], "recovered": []},
        )

    async def discover(
        self,
        *,
        intent: ExtractionIntent,
        draft: DiscoveryDraft,
        inputs: tuple[InferenceInput, ...],
        previous: DiscoveryDraft | None,
    ) -> DiscoveryDraft:
        """Produce a grounded local draft, preserving the first draft if repair is deferred."""
        review = CompactReview(
            runner=self.runner, maximum=self.maximum, evidence_budget=self.evidence_budget
        )

        options = draft.prompt.schema_options
        if options is None:
            raise InferenceError(message="Capture schema options for compact discovery.")

        approved = {
            item.name: item.meaning
            for item in draft.context.approved_definitions
            if isinstance(item.body, ConceptDefinition)
        }
        questions = {question.id: question.text for question in options.competency_questions}
        questions = questions or {
            "purpose": draft.context.model_description or "Find reusable meanings."
        }
        frame: dict[str, object] = {
            **SchemaContextMapper.purpose(draft=draft),
            "purpose": draft.context.model_description,
            "modeling_instructions": draft.prompt.effective_instructions,
            "question_scope": questions,
            "approved_concepts": approved,
            "review_limit": self.maximum,
        }
        receipts: list[ModelResponse] = []
        selected = await self._draft_window(
            intent=intent, inputs=inputs, frame=frame, questions=questions, receipts=receipts
        )
        draft_graph, binding_trace = await self._read_draft(
            intent=intent,
            inputs=inputs,
            frame=frame,
            selected=selected,
            questions=set(questions),
            approved=set(approved),
            receipts=receipts,
        )
        draft_response = Hashing.hash_bytes(content=receipts[-1].output_json.encode()).value
        cycle = CompactReview.repair_cycle(previous=previous)
        result, review, flags = await review.review(
            intent=intent,
            inputs=inputs,
            questions=questions,
            selected=selected,
            initial=draft_graph,
            approved=set(approved),
            receipts=receipts,
            frame={
                key: value
                for key, value in frame.items()
                if key not in {"question_plan", "vocabulary", "competency_questions"}
            }
            | {"repair_cycle": cycle},
        )

        return CompactProjectionMapper.finish(
            draft=draft,
            candidate=result,
            inputs=inputs,
            receipts=receipts,
            label_flags=flags,
            receipt={
                "mode": "whole-questions",
                "draft_passages": [i + 1 for i in selected],
                "draft_response": draft_response,
                "repair_cycle": cycle,
                **review,
                **CompactProjectionMapper.binding_audit(draft=result, trace=binding_trace),
            },
            rationale="Reviewed the original questions against the grounded draft.",
        )

    @staticmethod
    def _retrieve(
        *, inputs: tuple[InferenceInput, ...], questions: dict[str, str], plan: _Plan, budget: int
    ) -> tuple[int, ...]:
        """Allocate the evidence window across questions and fall back to a passage that fits."""
        by_question = {row.question_id: row for row in plan.focus}
        quota = budget // len(questions)
        picks: set[int] = set()
        for identity, question in questions.items():
            focus = by_question[identity]
            picks.update(
                CompactPassagesPolicy.select(
                    inputs=inputs,
                    queries=(question, *focus.queries),
                    hints=tuple(i - 1 for i in focus.passages),
                    budget=quota,
                )
            )

        if not picks:
            sizes = sorted(range(len(inputs)), key=lambda i: (len(inputs[i].text.encode()), i))
            if sizes and len(inputs[sizes[0]].text.encode()) <= budget:
                picks.add(sizes[0])

        if not picks:
            raise ResourceLimitError(
                message="No complete source passage fits the discovery budget."
            )

        return tuple(sorted(picks))

    @staticmethod
    def _check_compact_draft(*, draft: _SpanDraft, maximum: int) -> None:
        """Validate the size, names and facet claims of the initial draft."""
        _Draft.require_distinct(entries=draft.entries(), maximum=maximum)
        if draft.unresolved_facets:
            raise InferenceError(message="Use distinct previously issued facet IDs for draft gaps.")

    @staticmethod
    def _check_citations(*, rows: Iterable[Sequence[int]], count: int) -> None:
        """Reject citation numbers outside the supplied source passages."""
        if any(i > count for citations in rows for i in citations):
            raise InferenceError(message="Cite only supplied source passages.")

    @staticmethod
    def _selected_vocabulary(
        *, vocabulary: _Vocabulary, selected: tuple[int, ...]
    ) -> dict[str, object]:
        """Project the vocabulary and its citations into the selected passage window."""
        aliases = {original + 1: local for local, original in enumerate(selected, 1)}
        return {
            "entries": [
                {
                    **entry.model_dump(exclude={"citations"}),
                    "citations": [aliases[i] for i in entry.citations if i in aliases],
                }
                for entry in vocabulary.entries
            ]
        }

    @staticmethod
    def _check_orientation(*, orientation: _Orientation, questions: set[str], count: int) -> None:
        """Require the orientation to cover issued questions and cite supplied passages."""
        CompactDiscovery._check_citations(
            rows=(row.citations for row in orientation.entries), count=count
        )
        CompactDiscovery._check_plan(
            plan=_Plan(focus=orientation.focus), questions=questions, hints=set(range(1, count + 1))
        )

    @staticmethod
    def _check_plan(*, plan: _Plan, questions: set[str], hints: set[int]) -> None:
        """Require a single focus for each issued question and only available passage hints."""
        if (
            len(plan.focus) != len(questions)
            or {row.question_id for row in plan.focus} != questions
            or any(not set(row.passages) <= hints for row in plan.focus)
        ):
            raise InferenceError(
                message="Plan each issued question and use only supplied passage hints."
            )
