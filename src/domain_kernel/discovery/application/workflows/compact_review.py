"""Review the draft against the original questions and admit supported repairs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.loaders.prompt_loader import PromptLoader
from domain_kernel.discovery.application.mappers.repair_view_mapper import RepairViewMapper
from domain_kernel.discovery.application.policies.evidence.compact_passages_policy import (
    CompactPassagesPolicy,
)
from domain_kernel.discovery.application.schemas.compact.question_test import _QuestionTest
from domain_kernel.discovery.application.schemas.compact.repair_receipt import _RepairReceipt
from domain_kernel.discovery.application.schemas.compact.span_repair import _SpanRepair
from domain_kernel.discovery.application.state.batch_review_state import _BatchReviewState
from domain_kernel.discovery.application.value_objects.facet import Facet
from domain_kernel.discovery.application.value_objects.inventory import Inventory
from domain_kernel.discovery.application.value_objects.question_graph import _QuestionGraph
from domain_kernel.discovery.application.value_objects.review_batch import ReviewBatch
from domain_kernel.discovery.domain.policies.schema_discovery_policy import SchemaDiscoveryPolicy
from domain_kernel.shared.errors.resource_limit_error import ResourceLimitError
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.results.model_response import ModelResponse
    from domain_kernel.discovery.application.schemas.compact.draft import _Draft
    from domain_kernel.discovery.application.workflows.compact_stage_runner import (
        CompactStageRunner,
    )
    from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
    from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent


_QUESTION_REPAIR_BYTES = 28_000


@dataclass(frozen=True, kw_only=True)
class CompactReview:
    """Review the draft against the original questions and admit supported repairs."""

    runner: CompactStageRunner
    maximum: int
    evidence_budget: int

    async def _question_pass(  # noqa: PLR0913 - Pin the graph, original questions and issued evidence.
        self,
        *,
        intent: ExtractionIntent,
        frame: dict[str, object],
        state: _BatchReviewState,
        batch: ReviewBatch,
        inputs: tuple[InferenceInput, ...],
        receipts: list[ModelResponse],
        gaps: tuple[_QuestionTest, ...] = (),
    ) -> dict[str, object]:
        """Review one group of original questions in its exact evidence frame."""
        inventory = Inventory.issue(corpus=inputs, selected=batch.selected)
        kind = "targeted" if gaps else "whole-graph"
        record: dict[str, object] = {
            "pass": kind,
            "question_targets": [facet.id for facet in batch.facets],
            "passages": [i + 1 for i in batch.selected],
            "source_bytes": sum(len(part.text.encode()) for part in inventory.inputs),
        }
        if not inventory.spans:
            return {**record, "failure": "No exact spans fit this question review."}

        try:
            response = await self.runner.run(
                intent=intent,
                stage=SchemaDiscoveryPolicy.COMPACT_REPAIR_STAGE,
                policy=PromptLoader.render(
                    name="compact/review.md",
                    values={
                        "addresses": PromptLoader.read(name="compact/addresses.md", suffix="\n"),
                        "repair_guidance": PromptLoader.read(name="compact/repair.md", suffix="\n")
                        if gaps
                        else "",
                    },
                ),
                model=_SpanRepair,
                inputs=inventory.inputs,
                frame={
                    **frame,
                    "question_scope": {facet.question_id: facet.text for facet in batch.facets},
                    "question_targets": [
                        {"facet_id": facet.id, "question_id": facet.question_id, "text": facet.text}
                        for facet in batch.facets
                    ],
                    "review_pass": kind,
                    "draft": RepairViewMapper.from_draft(
                        draft=state.graph, selected=batch.selected
                    ),
                    "read_only": sorted(state.protected),
                    **({"grounded_gaps": [test.model_dump() for test in gaps]} if gaps else {}),
                },
                receipts=receipts,
                validate=lambda _: None,
                attempt_limit=1,
            )
        except (InferenceError, ResourceLimitError) as error:
            return {**record, "failure": str(error)[:512]}

        applied = state.apply_independently(
            batch=batch,
            visible={row.name for row in state.graph.entries()},
            inventory=inventory,
            inputs=inputs,
            response=CompactReview._with_witness_examples(response=response, inventory=inventory),
        )

        return {
            **record,
            "response": Hashing.hash_bytes(content=receipts[-1].output_json.encode()).value,
            "example_fallback": "issued-witnesses",
            "edit_names": applied.names,
            "checked": applied.facets,
            "rejected": applied.rejected,
        }

    async def review(  # noqa: PLR0913 - Reuse the pinned compact discovery frame.
        self,
        *,
        intent: ExtractionIntent,
        inputs: tuple[InferenceInput, ...],
        frame: dict[str, object],
        questions: dict[str, str],
        selected: tuple[int, ...],
        initial: _Draft,
        approved: set[str],
        receipts: list[ModelResponse],
    ) -> tuple[_Draft, dict[str, object], dict[str, str]]:
        """Apply supported review edits and retain incomplete question checks for recovery."""
        targets = tuple(
            Facet(id=i, question_id=key, text=value, queries=(), leads=())
            for i, (key, value) in enumerate(questions.items(), 1)
        )
        state = _BatchReviewState(
            graph=initial,
            approved=approved,
            maximum=self.maximum,
            review={},
            flags={},
            protected=set(),
            dependencies=[],
        )
        initial_scope = ReviewBatch(id=1, facets=targets, selected=selected)
        passes = [
            await self._question_pass(
                intent=intent,
                inputs=inputs,
                frame=frame,
                state=state,
                batch=initial_scope,
                receipts=receipts,
            )
        ]
        gaps = tuple(
            check
            for group in state.dependencies
            for check in group
            if check.status == "missing_model"
        )
        if gaps:
            missing = {check.question_id for check in gaps}
            # A check describing an absent link must not block the edit that repairs it.
            state.dependencies = [
                group
                for group in state.dependencies
                if not any(check.question_id in missing for check in group)
            ]
            budget = min(self.evidence_budget, _QUESTION_REPAIR_BYTES)
            focused = CompactPassagesPolicy.select(
                inputs=inputs,
                queries=tuple(
                    phrase
                    for check in gaps
                    for phrase in (
                        questions[check.question_id],
                        *(link.name.replace("-", " ") for link in check.links),
                        *(name.replace("-", " ") for name in check.concepts),
                    )
                ),
                hints=tuple(
                    dict.fromkeys(w.citation - 1 for check in gaps for w in check.witnesses)
                ),
                budget=budget,
            )
            if focused:
                retry_scope = ReviewBatch(
                    id=2,
                    facets=tuple(facet for facet in targets if facet.question_id in missing),
                    selected=tuple(sorted(focused)),
                )
                passes.append(
                    await self._question_pass(
                        intent=intent,
                        inputs=inputs,
                        frame=frame,
                        state=state,
                        batch=retry_scope,
                        receipts=receipts,
                        gaps=gaps,
                    )
                )

        return (
            state.graph,
            CompactReview._whole_question_receipt(passes=passes, state=state, targets=targets),
            state.flags,
        )

    @staticmethod
    def _with_witness_examples(*, response: _SpanRepair, inventory: Inventory) -> _SpanRepair:
        """Use already cited text for supported checks that omit an example."""
        checks = [
            check.model_copy(
                update={
                    "example": "\n\n".join(
                        inventory.spans[key].quote for key in dict.fromkeys(check.witnesses)
                    )
                }
            )
            if check.status == "supported"
            and check.example is None
            and check.witnesses
            and set(check.witnesses) <= inventory.spans.keys()
            else check
            for check in response.checks
        ]
        return response.model_copy(update={"checks": checks})

    @staticmethod
    def _whole_question_receipt(
        *,
        passes: list[dict[str, object]],
        state: _BatchReviewState,
        targets: tuple[Facet, ...],
    ) -> dict[str, object]:
        """Summarize review outcomes that still match the final draft graph."""
        check_rows = TypeAdapter(list[dict[str, object]])
        span_rows = TypeAdapter(dict[int, list[dict[str, str | int]]])
        indexes = TypeAdapter(list[int])
        checks: dict[int, dict[str, object]] = {}
        spans: dict[int, list[dict[str, str | int]]] = {}
        graph = _QuestionGraph.read(draft=state.graph, approved=state.approved)
        all_checks = TypeAdapter(list[_QuestionTest])
        for _, outcome in sorted(state.review.items()):
            rows = check_rows.validate_python(outcome["question_checks"])
            audit = span_rows.validate_python(outcome["facet_spans"])
            for row in rows:
                (identity,) = indexes.validate_python([row["facet_id"]])
                (test,) = all_checks.validate_python(
                    [{key: value for key, value in row.items() if key != "facet_id"}]
                )
                if graph.matches(test=test):
                    checks[identity], spans[identity] = row, audit[identity]

        pending = [
            str(item["pass"])
            for item in passes
            if indexes.validate_python(item["question_targets"])
            != indexes.validate_python(item.get("checked", []))
        ]

        return {
            "question_targets": [
                {"id": item.id, "question_id": item.question_id, "text": item.text}
                for item in targets
            ],
            "question_review": passes,
            "question_checks": [checks[i] for i in sorted(checks)],
            "facet_spans": spans,
            "repair_passages": sorted(
                {i for item in passes for i in indexes.validate_python(item["passages"])}
            ),
            "unresolved_questions": [
                item.question_id
                for item in targets
                if checks.get(item.id, {}).get("status") != "supported"
            ],
            "label_flags": state.flags,
            **(
                {
                    "post_admission_pending": pending,
                    "repair_failure": "Some original-question checks did not finish.",
                }
                if pending
                else {}
            ),
        }

    @staticmethod
    def repair_cycle(*, previous: DiscoveryDraft | None) -> int:
        """Return the next repair cycle from the previously stored discovery draft."""
        return 0 if previous is None else _RepairReceipt.reopen(draft=previous).repair_cycle + 1
