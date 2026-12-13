"""Discovery batch review state."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.policies.evidence import (
    schema_evidence_policy as schema_evidence,
)
from domain_kernel.discovery.application.schemas.compact.draft import _Draft
from domain_kernel.discovery.application.schemas.compact.facet_repair import _FacetRepair
from domain_kernel.discovery.application.schemas.compact.facet_test import _FacetTest
from domain_kernel.discovery.application.schemas.compact.limits import _MAX_TESTS_PER_QUESTION
from domain_kernel.discovery.application.schemas.compact.span_graph import _SpanGraph
from domain_kernel.discovery.application.schemas.compact.span_repair import _SpanRepair
from domain_kernel.discovery.application.state.applied_review import _AppliedReview
from domain_kernel.discovery.application.state.span_bindings import _SpanBindings
from domain_kernel.discovery.application.value_objects.question_graph import _QuestionGraph

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.schemas.compact.edits import _Edits
    from domain_kernel.discovery.application.schemas.compact.question_test import _QuestionTest
    from domain_kernel.discovery.application.schemas.compact.span_check import _SpanCheck
    from domain_kernel.discovery.application.schemas.evidence.witness import Witness
    from domain_kernel.discovery.application.value_objects.facet import Facet
    from domain_kernel.discovery.application.value_objects.inventory import Inventory
    from domain_kernel.discovery.application.value_objects.review_batch import ReviewBatch

__all__ = ["_BatchReviewState"]


@dataclass(kw_only=True)
class _BatchReviewState:
    """Apply a batch atomically against the latest graph, protecting already checked work."""

    graph: _Draft
    approved: set[str]
    maximum: int
    review: dict[int, dict[str, object]]
    flags: dict[str, str]
    protected: set[str]
    dependencies: list[tuple[_QuestionTest, ...]]

    def _apply(
        self,
        *,
        batch: ReviewBatch,
        visible: set[str],
        inventory: Inventory,
        inputs: tuple[InferenceInput, ...],
        response: _SpanRepair,
    ) -> None:
        """Apply one candidate edit and verify its admitted evidence and question effects."""
        questions = {facet.question_id for facet in batch.facets}
        current = {row.name for row in self.graph.entries()}
        edits = {row.name for row in response.upsert.entries()}
        original_edits = (edits & current) | set(response.drop)
        labels = {row.name for row in (*response.label_edits, *response.label_flags)}
        blocked = (
            (original_edits - visible)
            | ((edits | set(response.drop) | labels) & self.protected)
            | (labels - visible)
            | (labels & self.flags.keys())
        )
        if blocked:
            detail = ", ".join(sorted(blocked))[:400]
            raise InferenceError(
                message=f"Keep proposals owned or already checked elsewhere: {detail}."
            )

        repair, additions, audit = _BatchReviewState._span_repair(
            repair=response,
            inventory=inventory,
            selected=batch.selected,
            questions=questions,
            feedback=True,
        )
        updated = _BatchReviewState._patch(
            draft=self.graph,
            repair=repair,
            additions=additions,
            approved=self.approved,
            maximum=self.maximum,
        )
        if response.checks:
            reviewed, checks, flags = _BatchReviewState._check_repair_response(
                repair=repair,
                draft=updated,
                approved=self.approved,
                questions=questions,
                texts=tuple(inputs[i].text for i in batch.selected),
                selected=batch.selected,
                facets=batch.facets,
            )
        else:
            reviewed, flags = _BatchReviewState._patch_labels(draft=updated, repair=repair)
            checks = {}

        self._require_previous_checks(draft=reviewed)
        self.graph = reviewed
        self.flags.update(flags)
        self.protected.update(edits | set(response.drop) | labels)
        if checks:
            tests, _ = _BatchReviewState._fixed_checks(repair=repair, facets=batch.facets)
            self._protect(tests=tests)
            prior = self.review.get(batch.id)
            if prior is not None:
                rows = TypeAdapter(list[dict[str, object]])
                spans = TypeAdapter(dict[int, list[dict[str, str | int]]])
                checks["question_checks"] = [
                    *rows.validate_python(prior["question_checks"]),
                    *rows.validate_python(checks["question_checks"]),
                ]
                audit = {**spans.validate_python(prior["facet_spans"]), **audit}

            self.review[batch.id] = {**checks, "facet_spans": audit}

    def _require_previous_checks(self, *, draft: _Draft) -> None:
        """Reject a patch that invalidates an already supported question."""
        graph = _QuestionGraph.read(draft=draft, approved=self.approved)
        for previous in self.dependencies:
            for test in previous:
                if not graph.matches(test=test):
                    label = f"{test.question_id}: {test.facet[:120]}"
                    raise InferenceError(message=f"Keep the previously accepted check for {label}.")

    def _protect(self, *, tests: list[_QuestionTest]) -> None:
        """Retain the checks and graph entries protected against this repair."""
        self.dependencies.append(tuple(tests))
        for check in tests:
            if check.status == "supported":
                self.protected.update(check.concepts)
                self.protected.update(link.name for link in check.links)
                self.protected.update(
                    name for link in check.links for name in (link.source, link.target)
                )

    def apply_independently(
        self,
        *,
        batch: ReviewBatch,
        visible: set[str],
        inventory: Inventory,
        inputs: tuple[InferenceInput, ...],
        response: _SpanRepair,
    ) -> _AppliedReview:
        """Admit the supported repair groups without coupling unrelated edits."""
        applied = _AppliedReview()

        def admit(*, piece: _SpanRepair, scope: ReviewBatch) -> str | None:
            """Admit review updates only after their edits and evidence have been checked."""
            try:
                self._apply(
                    batch=scope,
                    visible=visible,
                    inventory=inventory,
                    inputs=inputs,
                    response=piece,
                )
            except InferenceError as error:
                return str(error)

            return None

        for group in _BatchReviewState._review_edit_groups(draft=self.graph, response=response):
            piece = _BatchReviewState._edit_subset(response=response, names=group)
            if (reason := admit(piece=piece, scope=batch)) is not None:
                applied.rejected.append(f"{', '.join(sorted(group))}: {reason}")
            else:
                applied.names.extend(sorted(group))

        checks = _BatchReviewState._checks_by_facet(response=response)
        for facet in batch.facets:
            choices = checks.get(facet.id, ())
            if len(choices) != 1:
                applied.rejected.append(f"Facet {facet.id}: return exactly one check.")
                continue

            piece = _BatchReviewState._edit_subset(response=response, names=set()).model_copy(
                update={"checks": list(choices)}
            )
            reason = admit(piece=piece, scope=replace(batch, facets=(facet,)))
            if reason is None:
                applied.facets.append(facet.id)
            else:
                applied.rejected.append(f"Facet {facet.id}: {reason}")

        return applied

    @staticmethod
    def _span_repair(
        *,
        repair: _SpanRepair,
        inventory: Inventory,
        selected: tuple[int, ...],
        questions: set[str],
        feedback: bool = False,
    ) -> tuple[_FacetRepair, _Draft, dict[int, list[dict[str, str | int]]]]:
        """Bind all repair edits and checks to issued spans in the current evidence window."""
        bindings = _SpanBindings.collect(
            raw=repair.upsert, inventory=inventory, questions=questions
        )
        if bindings.pending or len(bindings.bound) != len(repair.upsert.entries()):
            if feedback and bindings.pending:
                detail = ", ".join(
                    f"{name}: {reason}" for name, (_, reason) in bindings.pending.items()
                )
                raise InferenceError(message=f"Use valid evidence for these edits: {detail[:512]}.")
            raise InferenceError(message="Ground every semantic edit in valid issued spans.")

        additions = _Draft.from_entries(entries=bindings.bound.values())
        aliases = {original + 1: local for local, original in enumerate(selected, 1)}
        checks: list[_FacetTest] = []
        audit: dict[int, list[dict[str, str | int]]] = {}
        for row in repair.checks:
            if not set(row.witnesses) <= inventory.spans.keys():
                raise InferenceError(message="Check each facet using only issued spans.")

            spans = [inventory.spans[key] for key in dict.fromkeys(row.witnesses)]
            checks.append(
                _FacetTest.model_validate(
                    {
                        **row.model_dump(exclude={"witnesses"}),
                        "witnesses": [
                            _SpanBindings.span_witness(span=span, citation=aliases[span.passage])
                            for span in spans
                        ],
                    }
                )
            )
            audit[row.facet_id] = [span.receipt() for span in spans]

        return (
            _FacetRepair(
                drop=repair.drop,
                upsert=additions,
                checks=checks,
                label_edits=repair.label_edits,
                label_flags=repair.label_flags,
            ),
            additions,
            audit,
        )

    @staticmethod
    def _checks_by_facet(*, response: _SpanRepair) -> dict[int, list[_SpanCheck]]:
        """Collect the reported checks for each issued facet in response order."""
        checks: dict[int, list[_SpanCheck]] = {}
        for check in response.checks:
            checks.setdefault(check.facet_id, []).append(check)

        return checks

    @staticmethod
    def _review_edit_groups(*, draft: _Draft, response: _SpanRepair) -> list[set[str]]:
        """Group edits that must be applied together to retain relationship endpoints."""
        names = dict.fromkeys(
            [
                *(row.name for row in response.upsert.entries()),
                *response.drop,
                *(row.name for row in (*response.label_edits, *response.label_flags)),
            ]
        )
        connected: dict[str, set[str]] = {name: set() for name in names}
        semantic = set(response.drop) | {row.name for row in response.upsert.entries()}
        for link in (*draft.relationships, *response.upsert.relationships):
            if link.name not in semantic:
                continue

            for endpoint in {link.source, link.target} & semantic:
                connected[link.name].add(endpoint)
                connected[endpoint].add(link.name)

        groups: list[set[str]] = []
        remaining = set(names)
        for name in names:
            if name not in remaining:
                continue

            group = {name}
            stack = [name]
            remaining.remove(name)
            while stack:
                neighbors = connected[stack.pop()] & remaining
                remaining.difference_update(neighbors)
                group.update(neighbors)
                stack.extend(neighbors)

            groups.append(group)

        return groups

    @staticmethod
    def _edit_subset(*, response: _SpanRepair, names: set[str]) -> _SpanRepair:
        """Keep the proposed changes for one edit group and omit checks for the full batch."""
        return _SpanRepair(
            drop=[name for name in response.drop if name in names],
            upsert=_SpanGraph(
                concepts=[row for row in response.upsert.concepts if row.name in names],
                relationships=[row for row in response.upsert.relationships if row.name in names],
                questions=[row for row in response.upsert.questions if row.name in names],
            ),
            label_edits=[row for row in response.label_edits if row.name in names],
            label_flags=[row for row in response.label_flags if row.name in names],
            checks=[],
        )

    @staticmethod
    def _patch(
        *, draft: _Draft, repair: _Edits, additions: _Draft, approved: set[str], maximum: int
    ) -> _Draft:
        """Apply grounded edits and require the resulting draft to retain its endpoints."""
        dropped = set(repair.drop)
        replaced = {row.name for row in repair.upsert.entries()}
        if (
            len(dropped) != len(repair.drop)
            or dropped & replaced
            or not dropped <= {row.name for row in draft.entries()}
            or len(additions.entries()) != len(repair.upsert.entries())
        ):
            raise InferenceError(
                message="Use issued edit names and ground every repair in the supplied evidence."
            )

        edits = dropped | replaced
        result = _Draft(
            concepts=[
                *(row for row in draft.concepts if row.name not in edits),
                *additions.concepts,
            ],
            relationships=[
                *(row for row in draft.relationships if row.name not in edits),
                *additions.relationships,
            ],
            questions=[
                *(row for row in draft.questions if row.name not in edits),
                *additions.questions,
            ],
        )
        _Draft.require_distinct(entries=result.entries(), maximum=maximum)
        connected = _Draft.connected(candidate=result, approved=approved)
        if connected != result:
            raise InferenceError(
                message="Repair the affected relationships when an endpoint is removed."
            )

        return result

    @staticmethod
    def _patch_labels(*, draft: _Draft, repair: _FacetRepair) -> tuple[_Draft, dict[str, str]]:
        """Apply display labels and capture review flags for retained relationships."""
        labels = {row.name: row.display_name.strip() for row in repair.label_edits}
        flags = {row.name: row.reason.strip() for row in repair.label_flags}
        retained = {row.name for row in draft.relationships} - {
            row.name for row in repair.upsert.entries()
        }
        if (
            len(labels) != len(repair.label_edits)
            or len(flags) != len(repair.label_flags)
            or set(labels) & flags.keys()
            or not (labels.keys() | flags.keys()) <= retained
            or any(not label or len(label.splitlines()) != 1 for label in labels.values())
            or any(not reason for reason in flags.values())
        ):
            raise InferenceError(
                message="Use one nonblank label edit or review flag per unchanged relationship."
            )

        return draft.model_copy(
            update={
                "relationships": [
                    row.model_copy(update={"display_name": labels[row.name]})
                    if row.name in labels
                    else row
                    for row in draft.relationships
                ],
            }
        ), flags

    @staticmethod
    def _check_question_tests(  # noqa: PLR0913 - Check the draft in the exact evidence frame.
        *,
        tests: list[_QuestionTest],
        draft: _Draft,
        approved: set[str],
        questions: set[str],
        texts: tuple[str, ...],
        selected: tuple[int, ...],
    ) -> list[_QuestionTest]:
        """Validate the issued question checks against exact quotes and the draft graph."""
        facets = {(test.question_id, " ".join(test.facet.casefold().split())) for test in tests}
        counts = Counter(question for question, _ in facets)
        if (
            len(facets) != len(tests)
            or counts.keys() != questions
            or any(count > _MAX_TESTS_PER_QUESTION for count in counts.values())
        ):
            raise InferenceError(message="Report one to six distinct checks per issued question.")

        graph = _QuestionGraph.read(draft=draft, approved=approved)
        resolved: list[_QuestionTest] = []
        for test in tests:
            witnesses: list[Witness] = []
            for item in test.witnesses:
                if (
                    witness := schema_evidence.SchemaEvidencePolicy.resolve_witness(
                        item=item, texts=texts
                    )
                ) is None:
                    raise InferenceError(
                        message="Ground each question check in exact source quotes."
                    )

                witnesses.append(
                    witness.model_copy(update={"citation": selected[witness.citation - 1] + 1})
                )

            if test.status in ("supported", "missing_model"):
                if not witnesses or not test.example or not (test.concepts or test.links):
                    raise InferenceError(
                        message="Supply a grounded example and the model it requires."
                    )

                if not graph.matches(test=test):
                    raise InferenceError(
                        message="Check required concepts, endpoint direction and qualifiers."
                    )
            elif test.status == "clarify" and (not witnesses or not graph.matches(test=test)):
                raise InferenceError(
                    message="Link each clarification check to a grounded review question."
                )

            resolved.append(test.model_copy(update={"witnesses": witnesses}))

        return resolved

    @staticmethod
    def _check_repair_response(  # noqa: PLR0913 - Keep the draft and exact evidence frame explicit.
        *,
        repair: _FacetRepair,
        draft: _Draft,
        approved: set[str],
        questions: set[str],
        texts: tuple[str, ...],
        selected: tuple[int, ...],
        facets: tuple[Facet, ...],
    ) -> tuple[_Draft, dict[str, object], dict[str, str]]:
        """Validate batch checks and return the revised graph, receipt and label flags."""
        tests, facet_ids = _BatchReviewState._fixed_checks(repair=repair, facets=facets)
        checked = _BatchReviewState._check_question_tests(
            tests=tests,
            draft=draft,
            approved=approved,
            questions=questions,
            texts=texts,
            selected=selected,
        )
        checks = [test.model_dump() for test in checked]
        receipt: dict[str, object] = {"question_checks": checks}
        if facet_ids:
            for facet_id, row in zip(facet_ids, checks, strict=True):
                row["facet_id"] = facet_id

            unresolved = [
                facet_id
                for facet_id, row in zip(facet_ids, checked, strict=True)
                if row.status != "supported"
            ]
            receipt["unresolved_facets"] = unresolved
            receipt["unresolved_facet_count"] = len(unresolved)

        updated, flags = _BatchReviewState._patch_labels(draft=draft, repair=repair)
        receipt["label_edits"] = [row.model_dump() for row in repair.label_edits]
        receipt["label_flags"] = flags

        return updated, receipt, flags

    @staticmethod
    def _fixed_checks(
        *, repair: _FacetRepair, facets: tuple[Facet, ...]
    ) -> tuple[list[_QuestionTest], list[int]]:
        """Bind exactly one reported check to each issued facet."""
        planned = {facet.id: facet for facet in facets}
        issued = [check.facet_id for check in repair.checks]
        if len(issued) != len(planned) or set(issued) != planned.keys():
            raise InferenceError(message="Report exactly one check for every issued facet.")

        return [check.checked_as(facet=planned[check.facet_id]) for check in repair.checks], issued
