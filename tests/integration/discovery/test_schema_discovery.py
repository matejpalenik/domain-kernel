"""Exercise schema discovery through the public workflow with scripted receipts."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from typing import TYPE_CHECKING, override

import pytest
from pydantic import TypeAdapter

import domain_kernel as dk
from domain_kernel import (
    Client,
    ClientConfiguration,
    CompetencyQuestion,
    ConceptDefinition,
    DatabaseCompatibilityError,
    DatabaseInspection,
    DiscoveryDraft,
    DiscoveryFailure,
    InferenceError,
    Issue,
    LangGraphDiscoveryGateway,
    MissingCapabilityError,
    Model,
    ModelGateway,
    ModelKind,
    ModelRequest,
    ModelResponse,
    Person,
    PersonId,
    ReferenceDefinition,
    ReferenceDefinitionId,
    ReferencePack,
    ReferencePackSpec,
    RelationshipDefinition,
    RunStatus,
    SchemaDiscoveryOptions,
    StaleStateError,
    Statement,
    StatementForm,
    StatementIntent,
)
from domain_kernel.configuration import InferencePolicy
from domain_kernel.discovery.application.services import extract_proposals_service
from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
from domain_kernel.discovery.infrastructure.persistence.repositories import (
    sqlalchemy_discovery_runs,
)
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from pathlib import Path

    from domain_kernel import (
        Alignment,
        DiscoveryDraftId,
        DiscoveryProgress,
        DiscoveryResult,
        SourceRevision,
    )

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

_SAMPLE = "Work order WO-17 references machine M-03."


async def _workspace(  # noqa: PLR0913 - Script the captured inference messages and retry behavior.
    *,
    path: Path,
    gateway: ModelGateway,
    reference_pack: ReferencePack | None = None,
    texts: tuple[str, ...] = (_SAMPLE,),
    description: str = "Describe machine maintenance work orders.",
    proposal_limit: int | None = None,
    inference: InferencePolicy | None = None,
) -> tuple[Model, list[SourceRevision]]:
    client = Client(
        config=ClientConfiguration(
            base_dir=path,
            model_gateway=gateway,
            inference=inference
            or (
                InferencePolicy(max_proposals=proposal_limit)
                if proposal_limit is not None
                else InferencePolicy()
            ),
        )
    )
    project = await client.create_project(name="maintenance", actor="expert")
    model = await project.create_model(
        name="work",
        description=description,
        kind=ModelKind.PROPOSED,
        actor="expert",
        reference_pack=reference_pack,
    )
    captures = [
        await project.ingest_source(
            name=f"source-{index}",
            actor="expert",
            source=Statement(
                text=text,
                speaker=Person(id=PersonId(value="owner"), name="Lee", role="Owner"),
                context="Maintenance documents",
                form=StatementForm.QUOTATION,
                intent=StatementIntent.ASSERTION,
            ),
        )
        for index, text in enumerate(texts)
    ]
    sources = [item.revision for item in captures]
    return model, sources


class _WholeQuestionGateway(ModelGateway):
    supports_schema_discovery: bool = True

    def __init__(self, *, mode: str) -> None:
        super().__init__()
        self.mode: str = mode
        self.stages: list[str | None] = []
        self.scopes: list[list[str]] = []
        self.draft_bytes: int = 0
        self.draft_limit: object = None
        self.draft_output_bytes: int | None = None
        self.draft_timeout: float | None = None

    @override
    async def generate(self, *, request: ModelRequest) -> ModelResponse:
        stage = request.provider_stage
        self.stages.append(stage)
        frame = TypeAdapter(dict[str, object]).validate_json(request.context_json or "{}")
        fact: dict[str, object] = {
            "question_ids": ["purpose" if self.mode == "default" else "work"],
            "witnesses": ["E1.1"],
            "modality": "descriptive",
            "qualifiers": [],
            "applicability": "The reported case.",
        }
        concepts = [
            {
                **fact,
                "name": name,
                "display_name": name.title(),
                "meaning": f"The {name.replace('-', ' ')} in the report.",
            }
            for name in ("work-order", "machine")
        ]
        edge: dict[str, object] = {
            **fact,
            "name": "references-machine",
            "display_name": "references",
            "meaning": "The work order references the machine.",
            "source": "work-order",
            "target": "machine",
            "record_binding": None,
        }
        has_link = self.mode in (
            "default",
            "complete",
            "long",
            "unresolved",
            "unavailable-review",
            "missing-example",
            "missing-example-unissued",
            "missing-example-wrong-link",
        )
        if stage == "schema-compact-orientation":
            assert self.mode == "long"
            reply: dict[str, object] = {
                "entries": [],
                "focus": [
                    {"question_id": key, "queries": ["machine"], "passages": [1]}
                    for key in ("work", "machine")
                ],
            }
        elif stage == "schema-compact-draft":
            assert "facet_plan" not in frame
            self.draft_bytes = sum(len(part.text.encode()) for part in request.inputs)
            self.draft_limit = frame["review_limit"]
            self.draft_output_bytes = request.discovery_output_bytes
            self.draft_timeout = request.timeout_seconds
            reply = {
                "concepts": concepts,
                "relationships": [edge] if has_link else [],
                "questions": [],
                "unresolved_facets": [],
            }
        else:
            assert stage == "schema-compact-repair"
            scope = TypeAdapter(dict[str, str]).validate_python(frame.get("question_scope"))
            self.scopes.append(list(scope))
            if self.mode == "unavailable-review":
                raise InferenceError(message="The review call did not return.")
            targeted = frame.get("review_pass") == "targeted"
            if targeted and self.mode == "unavailable-repair":
                raise InferenceError(message="The targeted repair call did not return.")
            adds_link = targeted or self.mode == "bad-check"
            expected_link = {k: edge[k] for k in ("name", "source", "target")}
            if self.mode == "missing-example-wrong-link":
                expected_link["source"], expected_link["target"] = (
                    expected_link["target"],
                    expected_link["source"],
                )
            link_check = {
                "facet_id": 1,
                "example": None if self.mode.startswith("missing-") else _SAMPLE,
                "contrast": None,
                "status": "supported" if has_link or adds_link else "missing_model",
                "concepts": ["work-order", "machine"],
                "links": [expected_link | {"condition_slots": list[int]()}],
                "witnesses": ["E1.99"] if self.mode == "missing-example-unissued" else ["E1.1"],
                "reason": "The report names the machine referenced by this work order.",
            }
            other_check = {
                "facet_id": 2,
                "example": _SAMPLE,
                "contrast": None,
                "status": "insufficient" if self.mode == "unresolved" else "supported",
                "concepts": ["machine"],
                "links": [],
                "witnesses": ["E1.99"] if self.mode == "bad-check" else ["E1.1"],
                "reason": "This excerpt does not determine a machine policy.",
            }
            reply = {
                "upsert": {
                    "concepts": [],
                    "relationships": [edge] if adds_link else [],
                    "questions": [],
                },
                "drop": [],
                "label_edits": [],
                "label_flags": [],
                "checks": (
                    [link_check]
                    if targeted or self.mode == "default"
                    else [link_check, other_check]
                ),
            }
        return ModelResponse(model_id="test/whole-questions", output_json=json.dumps(reply))


@pytest.mark.parametrize("proposal_limit", [None, 10])
async def test_discover_defaults_to_whole_question_review(
    tmp_path: Path, *, proposal_limit: int | None
) -> None:
    gateway = _WholeQuestionGateway(mode="default")
    model, sources = await _workspace(path=tmp_path, gateway=gateway, proposal_limit=proposal_limit)
    run = await model.discover(actor="expert", sources=sources, idempotency_key="default")

    assert gateway.stages == ["schema-compact-draft", "schema-compact-repair"]
    assert gateway.scopes == [["purpose"]]
    assert gateway.draft_limit == (proposal_limit if proposal_limit is not None else 128)
    assert gateway.draft_output_bytes == 512 * 1024
    stage_timeout_seconds = 600.0
    assert gateway.draft_timeout == stage_timeout_seconds
    assert not run.failures
    repeated = await model.discover(actor="expert", sources=sources, idempotency_key="default")
    assert repeated == run
    assert gateway.stages == ["schema-compact-draft", "schema-compact-repair"]


@pytest.mark.parametrize("size", [512 * 1024, 512 * 1024 + 1])
async def test_public_discovery_enforces_the_response_byte_boundary(
    tmp_path: Path, *, size: int
) -> None:
    class PaddedDraft(_WholeQuestionGateway):
        @override
        async def generate(self, *, request: ModelRequest) -> ModelResponse:
            result = await super().generate(request=request)
            if request.provider_stage == "schema-compact-draft":
                payload = result.output_json
                return ModelResponse(model_id=result.model_id, output_json=payload.ljust(size))
            return result

    gateway = PaddedDraft(mode="default")
    model, sources = await _workspace(path=tmp_path, gateway=gateway)
    run = await model.discover(actor="expert", sources=sources)
    limit = 512 * 1024
    if size == limit:
        assert run.status is RunStatus.NEEDS_REVIEW
        assert gateway.stages == ["schema-compact-draft", "schema-compact-repair"]
    else:
        assert run.status is RunStatus.FAILED
        assert run.discovery_id is None
        assert "output budget" in run.failures[0].issue.message
        assert "schema-compact-repair" not in gateway.stages


@pytest.mark.parametrize("count", [128, 129])
async def test_public_discovery_enforces_the_item_boundary(tmp_path: Path, *, count: int) -> None:
    class ManyMeanings(_WholeQuestionGateway):
        @override
        async def generate(self, *, request: ModelRequest) -> ModelResponse:
            result = await super().generate(request=request)
            if request.provider_stage != "schema-compact-draft":
                return result
            body = TypeAdapter(dict[str, object]).validate_json(result.output_json)
            concepts = TypeAdapter(list[dict[str, object]]).validate_python(body["concepts"])
            extras = [
                {**concepts[0], "name": f"fixture-type-{number}"}
                for number in range(count - len(concepts) - 1)
            ]
            return ModelResponse(
                model_id=result.model_id,
                output_json=json.dumps({**body, "concepts": [*concepts, *extras]}),
            )

    gateway = ManyMeanings(mode="default")
    model, sources = await _workspace(path=tmp_path, gateway=gateway)
    run = await model.discover(actor="expert", sources=sources)
    limit = 128
    if count == limit:
        assert run.status is RunStatus.NEEDS_REVIEW
        assert gateway.stages == ["schema-compact-draft", "schema-compact-repair"]
    else:
        assert run.status is RunStatus.FAILED
        assert run.discovery_id is None
        assert "review limit" in run.failures[0].issue.message
        assert "schema-compact-repair" not in gateway.stages


@pytest.mark.parametrize(
    ("total_seconds", "expected_timeouts"),
    [(None, [600.0, 600.0, 600.0, 600.0]), (950.0, [600.0, 350.0])],
)
async def test_discovery_spends_one_inference_budget_across_attempts_and_review(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    total_seconds: float | None,
    expected_timeouts: list[float],
) -> None:
    clock = 0.0

    def monotonic() -> float:
        return clock

    class SlowDraft(_WholeQuestionGateway):
        def __init__(self) -> None:
            super().__init__(mode="default")
            self.timeouts: list[float] = []

        @override
        async def generate(self, *, request: ModelRequest) -> ModelResponse:
            nonlocal clock
            assert request.provider_stage == "schema-compact-draft"
            self.timeouts.append(request.timeout_seconds)
            clock += request.timeout_seconds
            if len(self.timeouts) < len(expected_timeouts):
                raise InferenceError(message="Draft timed out.", retryable=True)
            return await super().generate(request=request)

    monkeypatch.setattr(extract_proposals_service, "monotonic", monotonic)
    gateway = SlowDraft()
    model, sources = await _workspace(
        path=tmp_path,
        gateway=gateway,
        inference=InferencePolicy(timeout_seconds=total_seconds) if total_seconds else None,
    )
    run = await model.discover(actor="expert", sources=sources)
    assert gateway.timeouts == expected_timeouts
    assert clock == (total_seconds or 2400.0)
    assert run.status is RunStatus.PARTIALLY_FAILED
    assert run.discovery_id is not None
    assert [case async for case in model.iter_review_cases(run_id=run.id)]


@pytest.mark.parametrize("target", ["E1.3", "E1.6"])
async def test_public_discovery_keeps_ordered_roles_inside_one_record(
    tmp_path: Path, *, target: str
) -> None:
    class SeparateFields(_WholeQuestionGateway):
        @override
        async def generate(self, *, request: ModelRequest) -> ModelResponse:
            result = await super().generate(request=request)
            if request.provider_stage != "schema-compact-draft":
                return result
            assert "[E1.2] Work order: WO-17" in request.inputs[0].text
            assert "[E1.3] Machine: M-03" in request.inputs[0].text
            assert "[E1.6] Machine: M-12" in request.inputs[0].text
            body = TypeAdapter(dict[str, object]).validate_json(result.output_json)
            (edge,) = TypeAdapter(list[dict[str, object]]).validate_python(body["relationships"])
            edge.update(
                record_binding={"anchor": "E1.1", "source": "E1.2", "target": target},
                witnesses=["E1.1", "E1.2", target],
            )
            return ModelResponse(
                model_id=result.model_id, output_json=json.dumps({**body, "relationships": [edge]})
            )

    gateway = SeparateFields(mode="default")
    model, sources = await _workspace(
        path=tmp_path,
        gateway=gateway,
        texts=(
            (
                "# Entry A\nWork order: WO-17\nMachine: M-03\n"
                "# Entry B\nWork order: WO-18\nMachine: M-12"
            ),
        ),
    )
    run = await model.discover(actor="expert", sources=sources)
    cases = [case async for case in model.iter_review_cases(run_id=run.id)]
    concepts = {d.name: d for case in cases for d in case.definitions}
    if target == "E1.3":
        edge = concepts["references-machine"].body
        assert isinstance(edge, RelationshipDefinition)
        assert edge.source_concept_id == concepts["work-order"].id
        assert edge.target_concept_id == concepts["machine"].id
    else:
        assert "references-machine" not in concepts
        assert run.status is RunStatus.PARTIALLY_FAILED


@pytest.mark.parametrize(
    ("mode", "targeted", "link", "partial"),
    [
        ("complete", False, True, False),
        ("missing-example", False, True, False),
        ("missing-example-unissued", False, True, True),
        ("missing-example-wrong-link", False, True, True),
        ("missing-gap-example", False, False, True),
        ("targeted", True, True, False),
        ("unresolved", False, True, False),
        ("bad-check", False, True, True),
        ("unavailable-review", False, True, True),
        ("unavailable-repair", True, False, True),
    ],
)
async def test_question_led_review_reopens_only_a_grounded_missing_link(
    tmp_path: Path, *, mode: str, targeted: bool, link: bool, partial: bool
) -> None:
    gateway = _WholeQuestionGateway(mode=mode)
    model, sources = await _workspace(path=tmp_path, gateway=gateway, texts=(_SAMPLE,))
    run = await model.discover(
        actor="expert",
        sources=sources,
        schema_options=SchemaDiscoveryOptions(
            competency_questions=(
                CompetencyQuestion(id="work", text="What does the work order reference?"),
                CompetencyQuestion(id="machine", text="How is the machine represented?"),
            ),
        ),
    )
    assert gateway.stages == ["schema-compact-draft", *["schema-compact-repair"] * (1 + targeted)]
    assert gateway.scopes == (
        [["work", "machine"], ["work"]] if targeted else [["work", "machine"]]
    )
    assert bool(run.failures) is partial
    assert (
        any(
            [
                case.definitions[0].name == "references-machine"
                async for case in model.iter_review_cases(run_id=run.id)
            ]
        )
        is link
    )


@pytest.mark.parametrize("on_relationship", [True, False])
async def test_question_review_requires_the_qualifier_on_the_cited_relationship(
    tmp_path: Path, *, on_relationship: bool
) -> None:
    qualifier = "Only after the supervisor signs."
    sample = "Work order WO-17 references machine M-03 only after the supervisor signs."

    class QualificationGateway(_WholeQuestionGateway):
        @override
        async def generate(self, *, request: ModelRequest) -> ModelResponse:
            result = await super().generate(request=request)
            body = TypeAdapter(dict[str, object]).validate_json(result.output_json)
            if request.provider_stage == "schema-compact-draft":
                key = "relationships" if on_relationship else "concepts"
                rows = TypeAdapter(list[dict[str, object]]).validate_python(body[key])
                rows[0]["qualifiers"] = [qualifier]
                body[key] = rows
            else:
                (check,) = TypeAdapter(list[dict[str, object]]).validate_python(body["checks"])
                (link,) = TypeAdapter(list[dict[str, object]]).validate_python(check["links"])
                check.update(example=sample, links=[{**link, "condition_slots": [2]}])
                body["checks"] = [check]
            return ModelResponse(model_id=result.model_id, output_json=json.dumps(body))

    gateway = QualificationGateway(mode="default")
    model, sources = await _workspace(path=tmp_path, gateway=gateway, texts=(sample,))
    run = await model.discover(actor="expert", sources=sources)

    expected_status = RunStatus.NEEDS_REVIEW if on_relationship else RunStatus.PARTIALLY_FAILED
    assert run.status is expected_status
    assert gateway.stages == ["schema-compact-draft", "schema-compact-repair"]
    assert "references-machine" in {
        definition.name
        async for case in model.iter_review_cases(run_id=run.id)
        for definition in case.definitions
    }


async def test_question_led_drafting_bounds_long_evidence_without_generating_facets(
    tmp_path: Path,
) -> None:
    gateway = _WholeQuestionGateway(mode="long")
    model, sources = await _workspace(
        path=tmp_path,
        gateway=gateway,
        texts=(
            _SAMPLE,
            "Routine machine maintenance is logged.\n" * 550,
            "The work order is used for routine maintenance.\n" * 450,
            "Report the date of work order delivery.\n" * 550,
        ),
    )
    run = await model.discover(
        actor="expert",
        sources=sources,
        schema_options=SchemaDiscoveryOptions(
            competency_questions=(
                CompetencyQuestion(id="work", text="What does the work order reference?"),
                CompetencyQuestion(id="machine", text="How is the machine represented?"),
            ),
        ),
    )
    assert gateway.stages == [
        "schema-compact-orientation",
        "schema-compact-draft",
        "schema-compact-repair",
    ]
    projected_ceiling = 60_000
    assert 0 < gateway.draft_bytes <= projected_ceiling
    assert gateway.scopes == [["work", "machine"]]
    assert not run.failures


def _replace_pair(
    *, path: Path, current: DiscoveryResult, previous: DiscoveryResult | None
) -> None:
    with closing(sqlite3.connect(database=path)) as conn, conn:
        rows: list[tuple[bytes]] = conn.execute(
            "SELECT content FROM dk_discovery_run WHERE id=?", (current.id.value,)
        ).fetchall()
        ((raw,),) = rows
        run = RecordCodec.decode(content=raw, expected=DiscoveryRun)
        assert run.snapshot == current
        assert all(task.draft_id is not None for task in run.tasks)
        stale = replace(
            current,
            discovery_id=previous.discovery_id if previous else None,
            reconciliation_id=previous.reconciliation_id if previous else None,
        )
        assert (
            conn.execute(
                "UPDATE dk_discovery_run SET content=? WHERE id=?",
                (RecordCodec.encode(value=replace(run, snapshot=stale)), current.id.value),
            ).rowcount
            == 1
        )


async def _incomplete_expansion(
    *, monkeypatch: pytest.MonkeyPatch, current: Model, first: DiscoveryResult
) -> None:
    """The earlier pair remains the last usable result until alignment succeeds."""

    async def unavailable(
        _model: Model,
        *,
        actor: str,
        discovery_id: DiscoveryDraftId,
        idempotency_key: str | None = None,
    ) -> Alignment:
        assert actor == "expert"
        assert discovery_id != first.discovery_id
        assert idempotency_key
        raise MissingCapabilityError(message="Alignment unavailable.")

    with monkeypatch.context() as patch:
        patch.setattr(Model, "propose_alignment", unavailable)
        pending = await current.resume_discovery(actor="expert", run_id=first.id)
    assert pending.status is RunStatus.PARTIALLY_FAILED
    assert pending.discovery_id == first.discovery_id
    assert pending.reconciliation_id == first.reconciliation_id
    assert await current.get_discovery_run(run_id=first.id) == pending


@pytest.mark.parametrize("mode", ["complete", "unavailable-review"])
async def test_v23_restarts_partial_review_without_losing_its_run(
    tmp_path: Path,
    mode: str,
) -> None:
    gateway = _WholeQuestionGateway(mode="unavailable-review")
    model, sources = await _workspace(path=tmp_path, gateway=gateway)
    options = SchemaDiscoveryOptions(
        competency_questions=(
            CompetencyQuestion(id="work", text="What does the work order reference?"),
            CompetencyQuestion(id="machine", text="How is the machine represented?"),
        ),
    )
    partial = await model.discover(actor="expert", sources=sources, schema_options=options)
    assert partial.status is RunStatus.PARTIALLY_FAILED
    assert partial.discovery_id is not None
    assert [case async for case in model.iter_review_cases(run_id=partial.id)]

    restarted = _WholeQuestionGateway(mode=mode)
    client = Client(config=ClientConfiguration(base_dir=tmp_path, model_gateway=restarted))
    project = await client.get_project(name="maintenance")
    reopened = await project.get_model(name="work")
    complete = await reopened.resume_discovery(actor="expert", run_id=partial.id)
    assert complete.id == partial.id
    assert complete.prompt == partial.prompt
    if mode == "complete":
        assert complete.status is RunStatus.NEEDS_REVIEW
        assert not complete.failures
    else:
        assert complete.status is RunStatus.PARTIALLY_FAILED
        assert complete.failures
    assert complete.discovery_id != partial.discovery_id
    assert await reopened.get_discovery_run(run_id=complete.id) == complete
    assert (await client.inspect_database()).status == "ready"

    fresh = await reopened.list_review_cases(
        reconciliation_id=complete.reconciliation_id, kind=dk.CaseKind.SOURCE_ALIGNMENT
    )
    inspected = await reopened.preview_decision(
        case=fresh.items[0], decision=dk.AcceptChanges(reason="Check updated evidence.")
    )
    (scope,) = inspected.runs
    assert scope.outcome.version == complete.version
    assert any(
        attempt.failures == partial.failures
        and attempt.version == partial.version
        and attempt.status is RunStatus.PARTIALLY_FAILED
        for attempt in scope.previous
    )

    # Both pairs are genuine consolidations of the same source list, under different keys.
    path = tmp_path / ".domain-kernel/state.sqlite3"
    _replace_pair(path=path, current=complete, previous=partial)
    before = await asyncio.to_thread(path.read_bytes)
    assert (await client.inspect_database()).record_family == "discovery_run"
    with pytest.raises(DatabaseCompatibilityError):
        _ = await reopened.get_discovery_run(run_id=complete.id)
    with pytest.raises(DatabaseCompatibilityError):
        _ = await reopened.list_discovery_runs()
    with pytest.raises(DatabaseCompatibilityError):
        _ = await client.create_project(actor="writer", name="forbidden")
    assert before == await asyncio.to_thread(path.read_bytes)


@pytest.mark.parametrize("damage", ["narrower", "missing", "after_alignment_failure"])
async def test_partial_run_requires_its_expanded_consolidation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    gateway = _WholeQuestionGateway(mode="unavailable-review")
    model, sources = await _workspace(
        path=tmp_path,
        gateway=gateway,
        inference=InferencePolicy(max_input_bytes=16_000),
        texts=(_SAMPLE, "Routine machine maintenance is logged.\n" * 500),
    )
    options = SchemaDiscoveryOptions(
        competency_questions=(
            CompetencyQuestion(id="work", text="What does the work order reference?"),
            CompetencyQuestion(id="machine", text="How is the machine represented?"),
        ),
    )
    first = await model.discover(
        actor="expert", sources=sources, schema_options=options, idempotency_key="run"
    )
    assert first.status is RunStatus.PARTIALLY_FAILED
    assert first.discovery_id is not None
    assert any(failure.source == sources[1] for failure in first.failures)

    config = ClientConfiguration(base_dir=tmp_path, model_gateway=gateway)
    client = Client(config=config)
    current = await (await client.get_project(name="maintenance")).get_model(name="work")
    if damage == "after_alignment_failure":
        await _incomplete_expansion(monkeypatch=monkeypatch, current=current, first=first)
        assert (await client.inspect_database()).status == "ready"

    expanded = await current.resume_discovery(
        actor="expert", run_id=first.id, idempotency_key="repair"
    )
    assert expanded.status is RunStatus.PARTIALLY_FAILED
    assert expanded.discovery_id is not None
    assert expanded.discovery_id != first.discovery_id
    assert expanded.reconciliation_id != first.reconciliation_id
    assert all(failure.source is None for failure in expanded.failures)
    assert (await client.inspect_database()).status == "ready"
    assert await current.get_discovery_run(run_id=first.id) == expanded
    path = tmp_path / ".domain-kernel/state.sqlite3"
    _replace_pair(path=path, current=expanded, previous=None if damage == "missing" else first)
    before = await asyncio.to_thread(path.read_bytes)
    stages = tuple(gateway.stages)
    for reader in (client, Client(config=config)):
        reopened = await (await reader.get_project(name="maintenance")).get_model(name="work")
        report = await reader.inspect_database()
        assert report.record_family == "discovery_run"
        assert report.record_id == first.id.value
        with pytest.raises(DatabaseCompatibilityError):
            _ = await reopened.get_discovery_run(run_id=first.id)
        with pytest.raises(DatabaseCompatibilityError):
            _ = await reopened.list_discovery_runs()
        with pytest.raises(DatabaseCompatibilityError):
            _ = await reopened.resume_discovery(
                actor="expert", run_id=first.id, idempotency_key="repair"
            )
        with pytest.raises(DatabaseCompatibilityError):
            _ = await reopened.discover(
                actor="expert", sources=sources, schema_options=options, idempotency_key="run"
            )
        with pytest.raises(DatabaseCompatibilityError):
            await reader.initialize_database()
        with pytest.raises(DatabaseCompatibilityError):
            _ = await reader.create_project(actor="writer", name="forbidden")
        assert tuple(gateway.stages) == stages
        assert before == await asyncio.to_thread(path.read_bytes)


async def _align_middle_subset(
    *, middle: Model, first: DiscoveryResult, interrupt: bool, monkeypatch: pytest.MonkeyPatch
) -> Alignment:
    aligned: list[Alignment] = []
    original = Model.propose_alignment

    async def record(
        handle: Model,
        *,
        actor: str,
        discovery_id: DiscoveryDraftId,
        idempotency_key: str | None = None,
    ) -> Alignment:
        pair = await original(
            handle, actor=actor, discovery_id=discovery_id, idempotency_key=idempotency_key
        )
        aligned.append(pair)
        if interrupt:
            raise asyncio.CancelledError
        return pair

    with monkeypatch.context() as patch:
        patch.setattr(Model, "propose_alignment", record)
        if interrupt:
            with pytest.raises(asyncio.CancelledError):
                _ = await middle.resume_discovery(actor="expert", run_id=first.id)
        else:
            _ = await middle.resume_discovery(actor="expert", run_id=first.id)
    (pair,) = aligned
    return pair


@pytest.mark.parametrize("interrupt", [False, True])
async def test_partial_run_keeps_the_last_aligned_subset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, interrupt: bool
) -> None:
    gateway = _WholeQuestionGateway(mode="unavailable-review")
    model, sources = await _workspace(
        path=tmp_path,
        gateway=gateway,
        inference=InferencePolicy(max_input_bytes=16_000),
        texts=(
            _SAMPLE,
            "Routine machine maintenance is logged.\n" * 500,
            "The third machine needs maintenance.\n" * 2100,
        ),
    )
    options = SchemaDiscoveryOptions(
        competency_questions=(
            CompetencyQuestion(id="work", text="What does the work order reference?"),
            CompetencyQuestion(id="machine", text="How is the machine represented?"),
        ),
    )
    first = await model.discover(actor="expert", sources=sources, schema_options=options)
    assert first.status is RunStatus.PARTIALLY_FAILED
    assert first.discovery_id is not None

    def reader(limit: int, /) -> Client:
        return Client(
            config=ClientConfiguration(
                base_dir=tmp_path,
                model_gateway=gateway,
                inference=InferencePolicy(max_input_bytes=limit),
            )
        )

    middle = await (await reader(68_000).get_project(name="maintenance")).get_model(name="work")
    pair = await _align_middle_subset(
        middle=middle, first=first, interrupt=interrupt, monkeypatch=monkeypatch
    )
    assert pair.discovery_id != first.discovery_id
    previous = await middle.get_discovery_run(run_id=first.id)
    assert previous.discovery_id == (first.discovery_id if interrupt else pair.discovery_id)
    client = reader(84_000)
    current = await (await client.get_project(name="maintenance")).get_model(name="work")
    # Each source fits individually, but all three together exceed the limit.
    pending = await current.resume_discovery(
        actor="expert", run_id=first.id, idempotency_key="last"
    )
    assert pending.status is RunStatus.PARTIALLY_FAILED
    assert pending.discovery_id == pair.discovery_id
    assert pending.reconciliation_id == pair.id
    assert await current.get_discovery_run(run_id=first.id) == pending
    assert (await client.inspect_database()).status == "ready"
    path = tmp_path / ".domain-kernel/state.sqlite3"
    _replace_pair(path=path, current=pending, previous=first)
    before = await asyncio.to_thread(path.read_bytes)
    stages = tuple(gateway.stages)
    for check in (client, reader(84_000)):
        reopened = await (await check.get_project(name="maintenance")).get_model(name="work")
        assert (await check.inspect_database()).record_family == "discovery_run"
        with pytest.raises(DatabaseCompatibilityError):
            _ = await reopened.get_discovery_run(run_id=first.id)
        with pytest.raises(DatabaseCompatibilityError):
            _ = await reopened.list_discovery_runs()
        with pytest.raises(DatabaseCompatibilityError):
            _ = await reopened.resume_discovery(
                actor="expert", run_id=first.id, idempotency_key="last"
            )
        with pytest.raises(DatabaseCompatibilityError):
            _ = await check.create_project(actor="writer", name="forbidden")
        assert before == await asyncio.to_thread(path.read_bytes)
        assert tuple(gateway.stages) == stages


async def _refuse_superseded_repair(
    *,
    path: Path,
    cancelled: DiscoveryResult,
    previous: DiscoveryResult | None,
    client: Client,
    model: Model,
) -> None:
    _replace_pair(path=path, current=cancelled, previous=previous)
    before = await asyncio.to_thread(path.read_bytes)
    assert (await client.inspect_database()).record_family == "discovery_run"
    with pytest.raises(DatabaseCompatibilityError):
        _ = await model.get_discovery_run(run_id=cancelled.id)
    with pytest.raises(DatabaseCompatibilityError):
        _ = await model.resume_discovery(actor="expert", run_id=cancelled.id)
    with pytest.raises(DatabaseCompatibilityError):
        _ = await client.create_project(actor="writer", name="forbidden")
    assert before == await asyncio.to_thread(path.read_bytes)


async def _reject_changed_profile(*, path: Path, previous: DiscoveryResult, key: str) -> None:
    """An incompatible client cannot change an interrupted repair or consume its retry key."""

    class AlternateGateway(_WholeQuestionGateway):
        discovery_profile: str = "different-profile"

    gateway = AlternateGateway(mode="complete")
    client = Client(config=ClientConfiguration(base_dir=path, model_gateway=gateway))
    model = await (await client.get_project(name="maintenance")).get_model(name="work")
    database = path / ".domain-kernel/state.sqlite3"
    before = await asyncio.to_thread(database.read_bytes)
    with pytest.raises(StaleStateError, match="profile"):
        _ = await model.resume_discovery(actor="expert", run_id=previous.id, idempotency_key=key)
    assert not gateway.stages
    assert (await client.inspect_database()).status == "ready"
    assert await model.get_discovery_run(run_id=previous.id) == previous
    assert await asyncio.to_thread(database.read_bytes) == before


async def test_busy_repair_checkpoint_does_not_replace_the_discovery_outcome(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gateway = _WholeQuestionGateway(mode="unavailable-review")
    model, sources = await _workspace(path=tmp_path, gateway=gateway)
    options = SchemaDiscoveryOptions(
        competency_questions=(
            CompetencyQuestion(id="work", text="What does the work order reference?"),
            CompetencyQuestion(id="machine", text="How is the machine represented?"),
        ),
    )
    initial = await model.discover(actor="expert", sources=sources, schema_options=options)
    assert initial.status is RunStatus.PARTIALLY_FAILED
    gateway.mode = "complete"
    checkpoints = sqlalchemy_discovery_runs.SqlAlchemyDiscoveryRuns
    save = checkpoints.save
    repairs: list[DiscoveryDraftId] = []

    async def fail(
        repository: sqlalchemy_discovery_runs.SqlAlchemyDiscoveryRuns,
        *,
        run: DiscoveryRun,
        expected_version: int,
    ) -> None:
        await save(repository, run=run, expected_version=expected_version)
        state = run.snapshot
        if state.status is RunStatus.RECONCILING:
            assert state.discovery_id is not None
            repairs.append(state.discovery_id)
            raise DatabaseCompatibilityError(
                inspection=DatabaseInspection(
                    status="unavailable", code="database_busy", recovery_guidance="Retry."
                )
            )

    with monkeypatch.context() as patch:
        patch.setattr(checkpoints, "save", fail)
        with pytest.raises(DatabaseCompatibilityError) as error:
            _ = await model.resume_discovery(
                actor="expert", run_id=initial.id, idempotency_key="repair"
            )
    assert error.value.code == "database_busy"
    assert error.value.retryable
    client = Client(config=ClientConfiguration(base_dir=tmp_path, model_gateway=gateway))
    assert (await client.inspect_database()).status == "ready"
    reopened = await (await client.get_project(name="maintenance")).get_model(name="work")
    current = await reopened.get_discovery_run(run_id=initial.id)
    assert current.status is RunStatus.EXTRACTING
    assert current.discovery_id == initial.discovery_id
    await _reject_changed_profile(path=tmp_path, previous=current, key="repair")
    stages = tuple(gateway.stages)
    resumed = await reopened.resume_discovery(
        actor="expert", run_id=initial.id, idempotency_key="repair"
    )
    assert [resumed.discovery_id] == repairs
    assert resumed.discovery_id != initial.discovery_id
    assert resumed.status is RunStatus.NEEDS_REVIEW
    assert tuple(gateway.stages) == stages
    assert (await client.inspect_database()).status == "ready"
    _ = await client.create_project(actor="writer", name="after")


async def _interrupt_repair(
    *, model: Model, initial: DiscoveryResult, interrupt: str, monkeypatch: pytest.MonkeyPatch
) -> DiscoveryDraftId:
    align = Model.propose_alignment
    repairs: list[DiscoveryDraftId] = []
    reached = asyncio.Event()

    async def pause(
        handle: Model,
        *,
        actor: str,
        discovery_id: DiscoveryDraftId,
        idempotency_key: str | None = None,
        ontology_shortlist: bool = False,
    ) -> Alignment:
        repairs.append(discovery_id)
        if interrupt in {"extracted", "superseded", "cleared"}:
            reached.set()
            _ = await asyncio.Event().wait()
        result = await align(
            handle,
            actor=actor,
            discovery_id=discovery_id,
            idempotency_key=idempotency_key,
            ontology_shortlist=ontology_shortlist,
        )
        if interrupt == "aligned":
            reached.set()
            _ = await asyncio.Event().wait()
        return result

    def progress(update: DiscoveryProgress, /) -> None:
        if interrupt == "checkpointed" and update.stage is RunStatus.RECONCILING:
            reached.set()

    with monkeypatch.context() as patch:
        patch.setattr(Model, "propose_alignment", pause)
        async with asyncio.timeout(60), asyncio.TaskGroup() as group:
            job = group.create_task(
                model.resume_discovery(
                    actor="expert",
                    run_id=initial.id,
                    idempotency_key="repair",
                    on_progress=progress,
                )
            )
            _ = await reached.wait()
            assert job.cancel()
        assert job.cancelled()

    (repair,) = repairs
    return repair


def _legacy_extraction(
    *, conn: sqlite3.Connection, identifier: DiscoveryDraftId, wrong_request: bool = False
) -> str:
    """Earlier tagged completions bound the owner and draft ID without a result digest."""
    owners: list[tuple[str, str, str, str, str]] = conn.execute(
        """SELECT project_id, model_key, operation, request_key, request_hash
           FROM dk_operation WHERE operation='extract_proposals' AND result_id=?""",
        (identifier.value,),
    ).fetchall()
    (owner,) = owners
    if wrong_request:
        owner = (*owner[:4], Hashing.hash_bytes(content=b"other request").value)
    digest = Hashing.hash_json(
        value=("operation-result-v1", owner, "discovery_draft", identifier.value, None)
    )
    assert (
        conn.execute(
            """UPDATE dk_operation SET request_hash=?, result_version=?
           WHERE operation='extract_proposals' AND result_id=?""",
            (owner[-1], digest.value + "/", identifier.value),
        ).rowcount
        == 1
    )
    return owner[3]


async def _legacy_busy_checkpoint(
    *, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str = "none"
) -> tuple[_WholeQuestionGateway, DiscoveryResult, DiscoveryDraftId]:
    """Recreate the WS-1 results and failed checkpoint written after a busy commit."""
    gateway = _WholeQuestionGateway(mode="unavailable-review")
    model, sources = await _workspace(path=tmp_path, gateway=gateway)
    options = SchemaDiscoveryOptions(
        competency_questions=(
            CompetencyQuestion(id="work", text="What does the work order reference?"),
            CompetencyQuestion(id="machine", text="How is the machine represented?"),
        ),
    )
    initial = await model.discover(actor="expert", sources=sources, schema_options=options)
    assert initial.status is RunStatus.PARTIALLY_FAILED
    gateway.mode = "complete"
    repair = await _interrupt_repair(
        model=model, initial=initial, interrupt="aligned", monkeypatch=monkeypatch
    )
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        rows: list[tuple[bytes]] = conn.execute("SELECT content FROM dk_discovery_run").fetchall()
        ((raw,),) = rows
        run = RecordCodec.decode(content=raw, expected=DiscoveryRun)
        busy = DiscoveryFailure(
            source_label="schema",
            source=None,
            retryable=damage != "nonretryable",
            issue=Issue(
                code="database_busy",
                path=("schema",),
                message="The database is locked. Retry after the other operation finishes.",
            ),
        )
        state = replace(run.snapshot, status=RunStatus.PARTIALLY_FAILED, failures=(busy,))
        assert (
            conn.execute(
                "UPDATE dk_discovery_run SET content=? WHERE id=?",
                (RecordCodec.encode(value=replace(run, snapshot=state)), state.id.value),
            ).rowcount
            == 1
        )
        assert state.discovery_id is not None
        _ = _legacy_extraction(conn=conn, identifier=state.discovery_id)
        if damage != "modern":
            key = _legacy_extraction(
                conn=conn, identifier=repair, wrong_request=damage == "wrong_request"
            )
            if damage == "wrong_alignment":
                assert state.reconciliation_id is not None
                assert (
                    conn.execute(
                        """UPDATE dk_operation SET result_kind='alignment', result_version=NULL,
                       result_id=? WHERE operation='propose_alignment' AND request_key=?""",
                        (state.reconciliation_id.value, key),
                    ).rowcount
                    == 1
                )
    return gateway, state, repair


async def _refuse_repair(*, path: Path, state: DiscoveryResult, client: Client) -> None:
    before = await asyncio.to_thread(path.read_bytes)
    current = await (await client.get_project(name="maintenance")).get_model(name="work")
    assert (await client.inspect_database()).status == "incompatible"
    with pytest.raises(DatabaseCompatibilityError):
        _ = await current.get_discovery_run(run_id=state.id)
    with pytest.raises(DatabaseCompatibilityError):
        _ = await current.resume_discovery(actor="expert", run_id=state.id)
    with pytest.raises(DatabaseCompatibilityError):
        _ = await client.create_project(actor="writer", name="forbidden")
    assert await asyncio.to_thread(path.read_bytes) == before


@pytest.mark.parametrize(
    "damage",
    ["none", "nonretryable", "modern", "wrong_request", "wrong_alignment"],
)
async def test_upgrade_recovers_only_the_exact_busy_repair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    gateway, state, repair = await _legacy_busy_checkpoint(
        tmp_path=tmp_path, monkeypatch=monkeypatch, damage=damage
    )
    path = tmp_path / ".domain-kernel/state.sqlite3"
    stages = tuple(gateway.stages)
    client = Client(config=ClientConfiguration(base_dir=tmp_path, model_gateway=gateway))
    if damage != "none":
        await _refuse_repair(path=path, state=state, client=client)
        assert tuple(gateway.stages) == stages
        return
    before = await asyncio.to_thread(path.read_bytes)
    current = await (await client.get_project(name="maintenance")).get_model(name="work")
    assert (await client.inspect_database()).status == "ready"
    assert await current.get_discovery_run(run_id=state.id) == state
    assert (await current.list_discovery_runs()).items == (state,)
    assert await asyncio.to_thread(path.read_bytes) == before
    resumed = await current.resume_discovery(actor="expert", run_id=state.id)
    assert resumed.status is RunStatus.NEEDS_REVIEW
    assert resumed.discovery_id == repair
    assert resumed.reconciliation_id is not None
    assert (
        await current.get_alignment(alignment_id=resumed.reconciliation_id)
    ).discovery_id == repair
    assert (await client.inspect_database()).status == "ready"
    _ = await client.create_project(actor="writer", name="after")
    assert tuple(gateway.stages) == stages


@pytest.mark.parametrize("phase", ["busy", "callback", "resumed"])
@pytest.mark.parametrize("target", ["prior", "repair"])
async def test_upgrade_verifies_both_drafts_throughout_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, phase: str, target: str
) -> None:
    gateway, state, repair = await _legacy_busy_checkpoint(
        tmp_path=tmp_path, monkeypatch=monkeypatch
    )
    config = ClientConfiguration(base_dir=tmp_path, model_gateway=gateway)
    client = Client(config=config)
    current = await (await client.get_project(name="maintenance")).get_model(name="work")
    stages = tuple(gateway.stages)
    if phase == "callback":

        def stop(update: DiscoveryProgress, /) -> None:
            if update.stage is RunStatus.EXTRACTING:
                raise StaleStateError(message="Interrupted by host.")

        with pytest.raises(StaleStateError, match="Interrupted by host"):
            _ = await current.resume_discovery(actor="expert", run_id=state.id, on_progress=stop)
        assert (await current.get_discovery_run(run_id=state.id)).status is RunStatus.EXTRACTING
    elif phase == "resumed":
        resumed = await current.resume_discovery(actor="expert", run_id=state.id)
        assert resumed.discovery_id == repair
        assert resumed.status is RunStatus.NEEDS_REVIEW

    assert (await client.inspect_database()).status == "ready"
    path = tmp_path / ".domain-kernel/state.sqlite3"
    identifier = state.discovery_id if target == "prior" else repair
    assert identifier is not None
    with closing(sqlite3.connect(database=path)) as conn, conn:
        drafts: list[tuple[bytes]] = conn.execute(
            "SELECT result FROM dk_extraction WHERE identity=?", (identifier.value,)
        ).fetchall()
        ((result,),) = drafts
        draft = RecordCodec.decode(content=result, expected=DiscoveryDraft)
        receipt = "{}" if target == "prior" else '{"mapping_pending":true}'
        changed = replace(draft, schema_review_receipt=receipt)
        assert changed != draft
        assert (
            conn.execute(
                "UPDATE dk_extraction SET result=? WHERE identity=?",
                (RecordCodec.encode(value=changed), identifier.value),
            ).rowcount
            == 1
        )
    for reader in (client, Client(config=config)):
        await _refuse_repair(path=path, state=state, client=reader)
    assert tuple(gateway.stages) == stages


@pytest.mark.parametrize(
    "interrupt", ["extracted", "aligned", "callback", "checkpointed", "superseded", "cleared"]
)
async def test_cancelled_repair_resumes_the_exact_consolidation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interrupt: str
) -> None:
    gateway = _WholeQuestionGateway(mode="unavailable-review")
    model, sources = await _workspace(path=tmp_path, gateway=gateway)
    options = SchemaDiscoveryOptions(
        competency_questions=(
            CompetencyQuestion(id="work", text="What does the work order reference?"),
            CompetencyQuestion(id="machine", text="How is the machine represented?"),
        ),
    )
    initial = await model.discover(actor="expert", sources=sources, schema_options=options)
    assert initial.status is RunStatus.PARTIALLY_FAILED
    previous = initial
    if interrupt in {"superseded", "cleared"}:
        initial = await model.resume_discovery(actor="expert", run_id=previous.id)
        assert initial.status is RunStatus.PARTIALLY_FAILED
        assert initial.discovery_id != previous.discovery_id
    gateway.mode = "complete"
    repair = await _interrupt_repair(
        model=model,
        initial=initial,
        interrupt="aligned" if interrupt == "callback" else interrupt,
        monkeypatch=monkeypatch,
    )
    assert repair != initial.discovery_id
    client = Client(config=ClientConfiguration(base_dir=tmp_path, model_gateway=gateway))
    reopened = await (await client.get_project(name="maintenance")).get_model(name="work")
    cancelled = await reopened.get_discovery_run(run_id=initial.id)
    assert cancelled.status is RunStatus.CANCELLED
    assert cancelled.discovery_id == (
        repair if interrupt == "checkpointed" else initial.discovery_id
    )
    assert (await client.inspect_database()).status == "ready"
    if interrupt in {"superseded", "cleared"}:
        await _refuse_superseded_repair(
            path=tmp_path / ".domain-kernel/state.sqlite3",
            cancelled=cancelled,
            previous=previous if interrupt == "superseded" else None,
            client=client,
            model=reopened,
        )
        return
    await _reject_changed_profile(path=tmp_path, previous=cancelled, key="after-cancel")
    stages = tuple(gateway.stages)
    if interrupt == "callback":
        failure = StaleStateError(message="The host lost its lease.")

        def stop(update: DiscoveryProgress, /) -> None:
            if update.stage is RunStatus.EXTRACTING:
                raise failure

        with pytest.raises(StaleStateError) as caught:
            _ = await reopened.resume_discovery(
                actor="expert", run_id=initial.id, idempotency_key="after-cancel", on_progress=stop
            )
        assert caught.value is failure
        fresh = Client(config=ClientConfiguration(base_dir=tmp_path, model_gateway=gateway))
        assert (await fresh.inspect_database()).status == "ready"
        reopened = await (await fresh.get_project(name="maintenance")).get_model(name="work")
        pending = await reopened.get_discovery_run(run_id=initial.id)
        assert pending.status is RunStatus.EXTRACTING
        assert not pending.failures
        assert pending.discovery_id == initial.discovery_id
        _ = await fresh.create_project(actor="writer", name="unrelated")
    resumed = await reopened.resume_discovery(
        actor="expert", run_id=initial.id, idempotency_key="after-cancel"
    )
    assert resumed.discovery_id == repair
    assert resumed.status is RunStatus.NEEDS_REVIEW
    assert resumed.reconciliation_id is not None
    assert (
        await reopened.get_alignment(alignment_id=resumed.reconciliation_id)
    ).discovery_id == repair
    assert tuple(gateway.stages) == stages
    assert (await client.inspect_database()).status == "ready"
    _ = await client.create_project(actor="writer", name="after")


@pytest.mark.parametrize("mapping_available", [True, False])
async def test_v23_maps_after_local_review_and_preserves_draft_if_deferred(
    tmp_path: Path, *, mapping_available: bool
) -> None:
    class MappingGateway(_WholeQuestionGateway):
        def __init__(self) -> None:
            super().__init__(mode="default")
            self.calls: int = 0

        @override
        async def generate(self, *, request: ModelRequest) -> ModelResponse:
            if request.provider_stage != "schema-mapping":
                assert "Serialized hardware maintained at a site." not in (
                    request.context_json or ""
                )
                return await super().generate(request=request)
            self.stages.append(request.provider_stage)
            self.calls += 1
            frame = TypeAdapter(dict[str, object]).validate_json(request.context_json or "{}")
            assert "pairs" in frame
            assert request.inputs[0].text == _SAMPLE
            if self.calls == 1 or not mapping_available:
                raise InferenceError(message="Mapping provider unavailable.", retryable=True)
            return ModelResponse(
                model_id="test/mapping",
                output_json=(
                    '{"suggestions":[{"pair":1,"relation":"related",'
                    '"reason":"The work order concerns maintained hardware."}]}'
                ),
            )

    build = ReferencePack.compose(
        actor="expert",
        reason="Compare with a pinned manufacturing term.",
        spec=ReferencePackSpec(
            key="example.manufacturing",
            version="1.0.0",
            title="Manufacturing terms",
            applicability="Hardware maintenance.",
            provenance="Authored for the fixture.",
            license="Apache-2.0",
            definitions=[
                ReferenceDefinition(
                    id=ReferenceDefinitionId(value="hardware"),
                    name="hardware",
                    meaning="Serialized hardware maintained at a site.",
                    body=ConceptDefinition(),
                    provenance="Authored for the fixture.",
                )
            ],
        ),
    )
    assert build.pack is not None
    gateway = MappingGateway()
    model, sources = await _workspace(path=tmp_path, gateway=gateway, reference_pack=build.pack)
    run = await model.discover(actor="expert", sources=sources)
    assert gateway.stages[:2] == ["schema-compact-draft", "schema-compact-repair"]
    expected_mapping_calls = 2 if mapping_available else 4
    assert gateway.stages[2:] == ["schema-mapping"] * expected_mapping_calls
    expected_status = RunStatus.NEEDS_REVIEW if mapping_available else RunStatus.PARTIALLY_FAILED
    assert run.status is expected_status
    assert run.discovery_id is not None
    cases = [case async for case in model.iter_review_cases(run_id=run.id)]
    assert {d.name for case in cases for d in case.definitions} == {
        "work-order",
        "machine",
        "references-machine",
    }
    if not mapping_available:
        assert any("mapping" in item.issue.message for item in run.failures)


async def test_discover_rejects_a_standalone_only_gateway_before_persisting_run(
    tmp_path: Path,
) -> None:
    class StandaloneOnly(ModelGateway):
        @override
        async def generate(self, *, request: ModelRequest) -> ModelResponse:
            raise AssertionError("An unsupported discovery call must not reach inference.")

    model, sources = await _workspace(path=tmp_path, gateway=StandaloneOnly())
    with pytest.raises(MissingCapabilityError, match="structured schema discovery"):
        _ = await model.discover(actor="expert", sources=sources)
    assert not (await model.list_discovery_runs()).items


@pytest.mark.parametrize(("host_attempts", "draft_calls"), [(None, 4), (2, 2)])
async def test_langgraph_uses_v23_retry_budget_but_does_not_retry_review(
    tmp_path: Path, *, host_attempts: int | None, draft_calls: int
) -> None:
    expected_default_attempts = 4

    class RetryableStages(_WholeQuestionGateway):
        def __init__(self) -> None:
            super().__init__(mode="default")
            self.calls: list[tuple[str | None, float]] = []

        @override
        async def generate(self, *, request: ModelRequest) -> ModelResponse:
            self.calls.append((request.provider_stage, request.timeout_seconds))
            if (
                len(self.calls) < expected_default_attempts
                or request.provider_stage == "schema-compact-repair"
            ):
                raise InferenceError(message="Try again.", retryable=True)
            return await super().generate(request=request)

    provider = RetryableStages()
    gateway = LangGraphDiscoveryGateway(
        gateway=provider,
        profile="test-v23",
        directory=tmp_path / "journal",
        stage_timeout_seconds=30.0,
    )
    model, sources = await _workspace(
        path=tmp_path,
        gateway=gateway,
        inference=InferencePolicy(max_attempts=host_attempts) if host_attempts else None,
    )
    run = await model.discover(actor="expert", sources=sources)
    if host_attempts is None:
        assert run.status is RunStatus.PARTIALLY_FAILED
        assert [case async for case in model.iter_review_cases(run_id=run.id)]
    else:
        assert run.status is RunStatus.FAILED
        assert not [case async for case in model.iter_review_cases(run_id=run.id)]
    assert provider.calls == [
        *[("schema-compact-draft", 30.0)] * draft_calls,
        *([("schema-compact-repair", 30.0)] if host_attempts is None else []),
    ]


async def test_partial_review_requires_inspected_judgment_and_survives_reopen(
    tmp_path: Path,
) -> None:
    model, sources = await _workspace(
        path=tmp_path, gateway=_WholeQuestionGateway(mode="unavailable-review")
    )
    partial = await model.discover(
        actor="expert",
        sources=sources,
        schema_options=SchemaDiscoveryOptions(
            competency_questions=(
                CompetencyQuestion(id="work", text="What does the work order reference?"),
                CompetencyQuestion(id="machine", text="How is the machine represented?"),
            )
        ),
    )
    assert partial.status is RunStatus.PARTIALLY_FAILED
    cases = await model.list_review_cases(run_id=partial.id, kind=dk.CaseKind.SOURCE_ALIGNMENT)
    case = next(item for item in cases.items if item.definitions[0].name == "work-order")
    decision = dk.AcceptChanges(reason="Checked the source independently.")
    with pytest.raises(dk.InvalidDecisionError):
        _ = await model.record_decision(case=case, decision=decision, actor="expert")
    preview = await model.preview_decision(case=case, decision=decision)
    (scope,) = preview.runs
    assert scope.outcome.status is RunStatus.PARTIALLY_FAILED
    assert scope.outcome.run_id == partial.id
    assert scope.outcome.failures == partial.failures
    assert scope.proposals == case.proposal_ids
    assert scope.gaps
    assert preview.blockers
    assert not (await model.get_review_history(case_id=case.id)).items
    decisions = tuple(
        dk.ImpactAssessment(
            gap=gap,
            disposition=dk.ScopeDisposition.EXCLUDED,
            reason="Private check. Verified the independently supported work order.",
        )
        for gap in scope.gaps
    )
    receipt = await model.record_decision(
        preview=preview, assessments=decisions, actor="expert", idempotency_key="scope"
    )
    client = Client(config=ClientConfiguration(base_dir=tmp_path))
    project = await client.get_project(name="maintenance")
    reopened = await project.get_model(name="work")
    stored = await reopened.get_review_case(case_id=case.id)
    assert stored.review is not None
    assert stored.review.decision_id == receipt.decision_id
    assert stored.review.assessments == decisions
    assert stored.review.runs == preview.runs
    assert (
        await reopened.record_decision(
            case=case,
            decision=decision,
            assessments=decisions,
            actor="expert",
            idempotency_key="scope",
        )
        == receipt
    )
    assert (await client.inspect_database()).status == "ready"
    candidate = await reopened.compile(actor="expert")
    assert b"Private check" not in RecordCodec.encode(value=candidate)
    report = await reopened.validate(actor="expert", candidate=candidate)
    assert "scope_requires_wire_2" in {issue.code for issue in report.issues}


async def test_alignment_is_visible_but_cannot_be_approved_ahead_of_its_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model, sources = await _workspace(path=tmp_path, gateway=_WholeQuestionGateway(mode="default"))
    other = Client(config=ClientConfiguration(base_dir=tmp_path))
    reviewer = await (await other.get_project(name="maintenance")).get_model(name="work")
    align = Model.propose_alignment
    inspected: list[dk.ReviewImpact] = []
    decision = dk.AcceptChanges(reason="Verified the reported work order.")

    async def before_checkpoint(
        handle: Model,
        *,
        actor: str,
        discovery_id: DiscoveryDraftId,
        idempotency_key: str | None = None,
        ontology_shortlist: bool = False,
    ) -> Alignment:
        alignment = await align(
            handle,
            actor=actor,
            discovery_id=discovery_id,
            idempotency_key=idempotency_key,
            ontology_shortlist=ontology_shortlist,
        )
        cases = await reviewer.list_review_cases(reconciliation_id=alignment.id)
        case = next(item for item in cases.items if item.definitions[0].name == "work-order")
        preview = await reviewer.preview_decision(case=case, decision=decision)
        assert "discovery_not_ready" in {issue.code for issue in preview.blockers}
        with pytest.raises(dk.InvalidDecisionError):
            _ = await reviewer.record_decision(case=case, decision=decision, actor="reviewer")
        inspected.append(preview)
        return alignment

    monkeypatch.setattr(Model, "propose_alignment", before_checkpoint)
    run = await model.discover(actor="expert", sources=sources)
    assert run.status is RunStatus.NEEDS_REVIEW
    (earlier,) = inspected
    assert earlier.case is not None
    with pytest.raises(StaleStateError):
        _ = await reviewer.record_decision(preview=earlier, actor="reviewer")
    fresh = await reviewer.get_review_case(case_id=earlier.case.id)
    assert fresh.version == earlier.case.version
    assert fresh.inspection != earlier.case.inspection
    assert not (await model.get_review_history(case_id=fresh.id)).items
    _ = await reviewer.record_decision(case=fresh, decision=decision, actor="reviewer")
    assert (await model.get_definition(name="work-order")).revision == 1
