"""Exercise extraction, guarded replay and failure recovery with a detached gateway."""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import closing
from dataclasses import replace
from typing import TYPE_CHECKING, TypedDict, final

import pytest

from domain_kernel import (
    Client,
    ClientConfiguration,
    ConceptDefinition,
    DatabaseCompatibilityError,
    DefinitionStatus,
    DiscoveryDraftId,
    IdempotencyConflictError,
    InferenceError,
    LocalReplayGateway,
    MissingCapabilityError,
    ModelId,
    ModelRequest,
    ModelResponse,
)
from domain_kernel._database import SQLiteSettings, SQLiteUnitOfWorkFactory
from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
from domain_kernel.discovery.infrastructure.persistence.proposal_batch import _ProposalBatch
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from tests.support.discovery.create_discovery_workspace import (
    DISCOVERY_STATEMENT,
    create_discovery_workspace,
)

if TYPE_CHECKING:
    from pathlib import Path

    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


_RESPONSE = (
    '{"concepts":[{"name":"application-code","display_name":"Application code",'
    '"meaning":"A lookup code for a reviewed provision.","citations":[1],"confidence":null}],'
    '"relationships":[]}'
)


@final
class _Gateway:
    batch_proposals: bool = False

    def __init__(self, *, result: str = _RESPONSE, failures: int = 0) -> None:
        self.result = result
        self.failures = failures
        self.requests: list[ModelRequest] = []

    async def generate(self, *, request: ModelRequest) -> ModelResponse:
        self.requests.append(request)
        if len(self.requests) <= self.failures:
            raise InferenceError(retryable=True)
        return ModelResponse(
            output_json=self.result,
            model_id="stored/test-model",
            input_tokens=16,
            output_tokens=24,
        )


class _Selection(TypedDict):
    actor: str
    idempotency_key: str
    additional_instructions: str
    prompt_override: str


async def test_extraction_uses_the_same_gateway_and_reopens_exact_draft(tmp_path: Path) -> None:
    gateway = _Gateway(failures=1)
    model, revision = await create_discovery_workspace(path=tmp_path, gateway=gateway)
    arguments: _Selection = {
        "actor": "editor",
        "idempotency_key": "first-extraction",
        "additional_instructions": "Include the lookup code.",
        "prompt_override": "Draft application-owned meanings.",
    }
    draft = await model.extract_proposals(source_revisions=[revision], **arguments)
    first, retried = gateway.requests
    assert retried == first
    assert first.instructions == "Draft application-owned meanings."
    assert DISCOVERY_STATEMENT not in first.instructions
    assert first.inputs[0].text == DISCOVERY_STATEMENT
    assert "internal lookup codes" in (first.context_json or "")
    (proposal,) = draft.proposals
    assert type(proposal.definition.body) is ConceptDefinition
    assert proposal.evidence[0].source == revision
    assert proposal.definition.status is DefinitionStatus.PROPOSED
    assert draft.provenance.provider_model_id == "stored/test-model"
    assert draft.provenance.input_tokens is not None
    assert not (await model.list_review_cases()).items
    assert not (await model.list_discovery_runs()).items

    reopened = await Client(
        config=ClientConfiguration(
            base_dir=tmp_path,
            model_gateway=gateway,
        )
    ).get_project(name="recruitment")
    again = await reopened.get_model(name="locators")
    assert await again.extract_proposals(source_revisions=[revision], **arguments) == draft
    assert gateway.requests == [first, retried]
    with pytest.raises(IdempotencyConflictError):
        _ = await again.extract_proposals(
            source_revisions=[revision],
            actor="editor",
            idempotency_key="first-extraction",
            prompt_override="Draft application-owned meanings.",
            additional_instructions="Changed even though the override wins.",
        )
    with pytest.raises(ValueError, match="nonblank"):
        _ = await again.extract_proposals(
            source_revisions=[revision],
            actor="editor",
            prompt_override=" ",
        )
    assert gateway.requests == [first, retried]


@pytest.mark.parametrize(
    "damage", ["prompt", "batch_prompt", "run", "context", "source", "fingerprint"]
)
async def test_extraction_replay_requires_its_captured_intent(tmp_path: Path, damage: str) -> None:
    gateway = _Gateway()
    gateway.batch_proposals = damage == "batch_prompt"
    model, source = await create_discovery_workspace(path=tmp_path, gateway=gateway)
    original = await model.extract_proposals(
        actor="editor",
        source_revisions=[source],
        additional_instructions="Keep codes.",
        idempotency_key="original",
    )
    donor = await model.extract_proposals(
        actor="editor",
        source_revisions=[source],
        additional_instructions="Keep names.",
        idempotency_key="donor",
    )
    config = ClientConfiguration(base_dir=tmp_path, model_gateway=gateway)
    writer = Client(config=config)
    _ = await writer.create_project(actor="writer", name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    transactions = SQLiteUnitOfWorkFactory(settings=SQLiteSettings(path=path))
    async with transactions() as transaction, transaction.begin(read_only=True):
        assert (
            await transaction.extraction.draft(identifier=original.id, scope=model.scope)
            == original
        )
    with closing(sqlite3.connect(database=path)) as conn, conn:
        if damage in {"prompt", "batch_prompt"}:
            field = (
                "$.record.fields." + ("draft.fields." if gateway.batch_proposals else "") + "prompt"
            )
            _ = conn.execute(
                """UPDATE dk_extraction SET result=CAST(json_replace(CAST(result AS TEXT), ?,
                    json((SELECT json_extract(CAST(result AS TEXT), ?) FROM dk_extraction
                          WHERE identity=?))) AS BLOB) WHERE identity=?""",
                (field, field, donor.id.value, original.id.value),
            )
        else:
            rows: list[tuple[bytes]] = conn.execute(
                "SELECT intent FROM dk_extraction WHERE identity=?", (original.id.value,)
            ).fetchall()
            ((content,),) = rows
            intent = RecordCodec.decode(content=content, expected=ExtractionIntent)
            changed = {
                "run": replace(intent, run_id=donor.run_id),
                "context": replace(intent, context=replace(intent.context, workspace_revision=999)),
                "source": replace(intent, source_revisions=(replace(source, byte_length=0),)),
                "fingerprint": replace(intent, processing_fingerprint=donor.processing_fingerprint),
            }[damage]
            _ = conn.execute(
                "UPDATE dk_extraction SET intent=? WHERE identity=?",
                (RecordCodec.encode(value=changed), original.id.value),
            )
        assert conn.execute("SELECT changes()").fetchone() == (1,)

    before = await asyncio.to_thread(path.read_bytes)
    requests = tuple(gateway.requests)
    with pytest.raises(DatabaseCompatibilityError) as invalid:
        async with transactions() as transaction, transaction.begin(read_only=True):
            _ = await transaction.extraction.draft(identifier=original.id, scope=model.scope)
    for reader in (writer, Client(config=config)):
        report = await reader.inspect_database()
        assert report.record_family == "extraction_result"
        assert report.record_id == original.id.value
        assert invalid.value.inspection == report
        with pytest.raises(DatabaseCompatibilityError):
            _ = await reader.create_project(actor="writer", name="forbidden")
    with pytest.raises(DatabaseCompatibilityError):
        _ = await model.extract_proposals(
            actor="editor",
            source_revisions=[source],
            additional_instructions="Keep codes.",
            idempotency_key="original",
        )
    assert tuple(gateway.requests) == requests
    assert before == await asyncio.to_thread(path.read_bytes)


@pytest.mark.parametrize("damage", ["model", "revision"])
async def test_proposal_batch_requires_the_reserved_model_and_corpus(
    tmp_path: Path, damage: str
) -> None:
    gateway = _Gateway()
    gateway.batch_proposals = True
    model, source = await create_discovery_workspace(path=tmp_path, gateway=gateway)
    draft = await model.extract_proposals(
        actor="editor", source_revisions=[source], idempotency_key="original"
    )
    client = Client(config=ClientConfiguration(base_dir=tmp_path))
    _ = await client.create_project(actor="writer", name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        rows: list[tuple[str, bytes]] = conn.execute(
            "SELECT identity, result FROM dk_extraction WHERE identity<>?", (draft.id.value,)
        ).fetchall()
        ((identity, content),) = rows
        batch = RecordCodec.decode(
            content=content, expected=_ProposalBatch, root_type=_ProposalBatch
        )
        (proposal,) = batch.proposals
        scope, evidence = proposal.scope, proposal.evidence
        if damage == "model":
            scope = replace(scope, model_id=ModelId(value="another-model"))
        else:
            (citation,) = evidence
            other = replace(source, byte_length=source.byte_length + 1)
            evidence = (
                replace(
                    citation, source=other, processing=replace(citation.processing, source=other)
                ),
            )
        definition = replace(proposal.definition, scope=scope, evidence=evidence)
        changed = replace(proposal, scope=scope, evidence=evidence, definition=definition)
        payload = RecordCodec.encode(
            value=replace(batch, proposals=(changed,)), root_type=_ProposalBatch
        )
        assert (
            conn.execute(
                "UPDATE dk_extraction SET result=? WHERE identity=?", (payload, identity)
            ).rowcount
            == 1
        )

    before = await asyncio.to_thread(path.read_bytes)
    requests = tuple(gateway.requests)
    report = await client.inspect_database()
    assert report.record_family == "extraction_result"
    transactions = SQLiteUnitOfWorkFactory(settings=SQLiteSettings(path=path))
    with pytest.raises(DatabaseCompatibilityError) as invalid:
        async with transactions() as transaction, transaction.begin(read_only=True):
            _ = await transaction.extraction.draft(identifier=draft.id, scope=model.scope)
    assert invalid.value.inspection == report
    with pytest.raises(DatabaseCompatibilityError):
        _ = await model.extract_proposals(
            actor="editor", source_revisions=[source], idempotency_key="original"
        )
    with pytest.raises(DatabaseCompatibilityError):
        _ = await client.create_project(actor="writer", name="forbidden")
    assert tuple(gateway.requests) == requests
    assert before == await asyncio.to_thread(path.read_bytes)


@pytest.mark.parametrize(
    "damage", ["prompt_pair", "legacy_prompt", "inline", "batch", "same_request", "same_batch"]
)
async def test_extraction_rejects_another_outcome_in_the_same_scope(
    tmp_path: Path, damage: str
) -> None:
    gateway = _Gateway()
    gateway.batch_proposals = damage in ("batch", "same_batch")
    model, source = await create_discovery_workspace(path=tmp_path, gateway=gateway)
    original = await model.extract_proposals(
        actor="editor",
        source_revisions=[source],
        additional_instructions="Keep codes.",
        idempotency_key="original",
    )
    gateway.result = _RESPONSE.replace("application-code", "other-code")
    donor = await model.extract_proposals(
        actor="editor",
        source_revisions=[source],
        additional_instructions="Keep codes." if damage.startswith("same") else "Keep names.",
        idempotency_key="donor",
    )
    assert original.proposals != donor.proposals
    assert (original.processing_fingerprint == donor.processing_fingerprint) == damage.startswith(
        "same"
    )
    config = ClientConfiguration(base_dir=tmp_path, model_gateway=gateway)
    writer = Client(config=config)
    path = tmp_path / ".domain-kernel/state.sqlite3"
    key = original.id.value
    if damage == "legacy_prompt":
        with closing(sqlite3.connect(database=path)) as conn, conn:
            assert (
                conn.execute(
                    """UPDATE dk_operation SET result_kind='discovery_draft', result_version=NULL
                       WHERE result_id=?""",
                    (key,),
                ).rowcount
                == 1
            )
    assert (
        await model.extract_proposals(
            actor="editor",
            source_revisions=[source],
            additional_instructions="Keep codes.",
            idempotency_key="original",
        )
        == original
    )
    _ = await writer.create_project(actor="writer", name="warm")
    with closing(sqlite3.connect(database=path)) as conn, conn:
        if gateway.batch_proposals:
            rows: list[tuple[str, bytes]] = conn.execute(
                """SELECT identity, result FROM dk_extraction WHERE identity<>?
                   AND intent=(SELECT intent FROM dk_extraction WHERE identity=?)""",
                (key, key),
            ).fetchall()
            ((key, raw),) = rows
            batch = RecordCodec.decode(
                content=raw, expected=_ProposalBatch, root_type=_ProposalBatch
            )
            content = RecordCodec.encode(
                value=replace(batch, proposals=tuple(donor.proposals)), root_type=_ProposalBatch
            )
        elif damage in ("prompt_pair", "legacy_prompt"):
            intent_rows: list[tuple[bytes]] = conn.execute(
                "SELECT intent FROM dk_extraction WHERE identity=?", (key,)
            ).fetchall()
            ((raw,),) = intent_rows
            intent = RecordCodec.decode(content=raw, expected=ExtractionIntent)
            assert (
                conn.execute(
                    "UPDATE dk_extraction SET intent=? WHERE identity=?",
                    (RecordCodec.encode(value=replace(intent, prompt=donor.prompt)), key),
                ).rowcount
                == 1
            )
            content = RecordCodec.encode(value=replace(original, prompt=donor.prompt))
        else:
            content = RecordCodec.encode(value=replace(original, proposals=donor.proposals))
        assert (
            conn.execute(
                "UPDATE dk_extraction SET result=? WHERE identity=?", (content, key)
            ).rowcount
            == 1
        )

    before = await asyncio.to_thread(path.read_bytes)
    requests = tuple(gateway.requests)
    transactions = SQLiteUnitOfWorkFactory(settings=SQLiteSettings(path=path))
    for reader in (writer, Client(config=config)):
        report = await reader.inspect_database()
        assert report.record_family == "extraction_result"
        with pytest.raises(DatabaseCompatibilityError):
            async with transactions() as transaction, transaction.begin(read_only=True):
                _ = await transaction.extraction.draft(identifier=original.id, scope=model.scope)
        current = await (await reader.get_project(name="recruitment")).get_model(name="locators")
        with pytest.raises(DatabaseCompatibilityError):
            _ = await current.extract_proposals(
                actor="editor",
                source_revisions=[source],
                additional_instructions="Keep codes.",
                idempotency_key="original",
            )
        with pytest.raises(DatabaseCompatibilityError):
            await reader.initialize_database()
        with pytest.raises(DatabaseCompatibilityError):
            _ = await reader.create_project(actor="writer", name="forbidden")
        assert tuple(gateway.requests) == requests
        assert before == await asyncio.to_thread(path.read_bytes)


async def test_extraction_completion_requires_the_reserved_context(
    tmp_path: Path, database_backend: DatabaseBackend
) -> None:
    model, source = await create_discovery_workspace(
        path=tmp_path, gateway=_Gateway(), config=database_backend.config
    )
    original = await model.extract_proposals(actor="editor", source_revisions=[source])
    draft = replace(original, id=DiscoveryDraftId(value="pending"))
    intent = ExtractionIntent(
        id=draft.id,
        run_id=draft.run_id,
        source_revisions=(source,),
        context=draft.context,
        processing_fingerprint=draft.processing_fingerprint,
        prompt=draft.prompt,
    )
    transactions = database_backend.factory()
    async with transactions() as transaction, transaction.begin():
        await transaction.extraction.reserve(intent=intent)

    changed = replace(draft, context=replace(draft.context, workspace_revision=999))
    with pytest.raises(DatabaseCompatibilityError) as invalid:
        async with transactions() as transaction, transaction.begin():
            await transaction.extraction.complete(draft=changed)
    assert invalid.value.record_family == "extraction_intent"
    async with transactions() as transaction, transaction.begin():
        await transaction.extraction.complete(draft=draft)
    async with transactions() as transaction, transaction.begin(read_only=True):
        assert await transaction.extraction.draft(identifier=draft.id, scope=model.scope) == draft


@pytest.mark.parametrize(
    "output",
    [
        '{"concepts":',
        _RESPONSE.replace('"citations":[1]', '"citations":[]'),
        _RESPONSE.replace('"citations":[1]', '"citations":[2]'),
        _RESPONSE.replace('"confidence":null', '"confidence":null,"approved":true'),
    ],
)
async def test_malformed_responses_do_not_become_drafts(tmp_path: Path, output: str) -> None:
    gateway = _Gateway(result=output)
    model, revision = await create_discovery_workspace(path=tmp_path, gateway=gateway)
    with pytest.raises(InferenceError, match="Review provider output"):
        _ = await model.extract_proposals(
            actor="editor",
            source_revisions=[revision],
            idempotency_key="recover",
        )
    assert len(gateway.requests) == 1
    gateway.result = _RESPONSE
    recovered = await model.extract_proposals(
        actor="editor",
        source_revisions=[revision],
        idempotency_key="recover",
    )
    assert len(recovered.proposals) == 1


async def test_a_configured_gateway_is_required_only_for_extraction(tmp_path: Path) -> None:
    model, revision = await create_discovery_workspace(path=tmp_path, gateway=None)
    with pytest.raises(MissingCapabilityError, match="model gateway"):
        _ = await model.extract_proposals(actor="editor", source_revisions=[revision])
    case = await model.propose_definition(
        actor="editor",
        name="manual-code",
        meaning="An authored code.",
        body=ConceptDefinition(),
        reason="Review independently.",
    )
    assert case.definitions


@pytest.mark.parametrize(
    ("output", "code", "path"),
    [
        (_RESPONSE.replace("[1]", "[2]"), "invalid_citation", ("concepts", 0, "citations", 0)),
        (
            _RESPONSE.replace("null", '"secret-value"'),
            "invalid_confidence",
            ("concepts", 0, "confidence"),
        ),
        (_RESPONSE.replace('"name":', '"name2":'), "invalid_shape", ("concepts", 0, "name")),
        (
            _RESPONSE.replace(
                '"relationships":[]',
                '"relationships":[{"name":"links","source":"application-code","target":"secret-value","display_name":"Link","meaning":"Link","citations":[1],"confidence":null}]',
            ),
            "unknown_endpoint",
            ("relationships", 0, "target"),
        ),
    ],
)
async def test_standalone_extraction_reports_the_invalid_field(
    tmp_path: Path, output: str, code: str, path: tuple[str | int, ...]
) -> None:
    model, revision = await create_discovery_workspace(
        path=tmp_path, gateway=_Gateway(result=output)
    )
    with pytest.raises(InferenceError) as caught:
        _ = await model.extract_proposals(source_revisions=[revision], actor="reviewer")
    issue = caught.value.issue
    assert issue is not None
    assert issue.path[-len(path) :] == path
    assert issue.code == code
    assert "secret-value" not in issue.message


async def test_raw_response_replay_preserves_the_failed_field_without_inference(
    tmp_path: Path,
) -> None:

    provider = _Gateway(result=_RESPONSE.replace("[1]", "[9]"))
    path = tmp_path / "private" / "responses.sqlite3"
    recorder = LocalReplayGateway(path=path, profile="test-model-1", gateway=provider)
    model, revision = await create_discovery_workspace(path=tmp_path, gateway=recorder)
    with pytest.raises(InferenceError) as caught:
        _ = await model.extract_proposals(source_revisions=[revision], actor="reader")
    assert caught.value.issue is not None
    assert caught.value.issue.code == "invalid_citation"
    offline = LocalReplayGateway(path=path, profile="test-model-1")
    response = await offline.generate(request=provider.requests[0])
    assert response.output_json == provider.result
    assert path.stat().st_mode & 0o077 == 0
    assert len(provider.requests) == 1


async def test_journal_does_not_redispatch_an_uncertain_or_unretained_call(tmp_path: Path) -> None:
    broken = _Gateway(failures=1)
    path = tmp_path / "receipt.db"
    journal = LocalReplayGateway(path=path, profile="test", gateway=broken)
    model, revision = await create_discovery_workspace(path=tmp_path, gateway=journal)
    with pytest.raises(InferenceError, match="unresolved"):
        _ = await model.extract_proposals(source_revisions=[revision], actor="reader")
    assert len(broken.requests) == 1
    request = broken.requests[0]
    redacted = LocalReplayGateway(
        path=path, profile="digest-only", gateway=broken, retain_responses=False
    )
    _ = await redacted.generate(request=request)
    with pytest.raises(InferenceError, match="fingerprint"):
        _ = await LocalReplayGateway(path=path, profile="digest-only").generate(request=request)
    assert _RESPONSE.encode() not in path.read_bytes()
