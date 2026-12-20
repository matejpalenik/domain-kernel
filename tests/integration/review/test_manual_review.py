"""Exercise manual approval against a reopened SQLite workspace."""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import closing
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from domain_kernel import (
    AuditAction,
    AuditRecord,
    CaseStatus,
    Client,
    ClientConfiguration,
    ConceptDefinition,
    DefinitionKind,
    EditDefinition,
    InvalidDecisionError,
    ModelKind,
    RelationshipCardinality,
    RelationshipDefinition,
    StaleStateError,
)
from domain_kernel._database import DatabaseSchemaError, SchemaManager, SQLiteSettings
from domain_kernel.modeling.domain.errors.definition_not_found_error import DefinitionNotFoundError
from domain_kernel.review.domain.decisions import AcceptChanges, RejectChanges
from domain_kernel.shared.application.idempotency.idempotency_conflict_error import (
    IdempotencyConflictError,
)
from domain_kernel.shared.infrastructure.persistence.repositories import sqlalchemy_audit_repository

if TYPE_CHECKING:
    from pathlib import Path

    from domain_kernel.review.domain.models import ReviewCase
    from tests.support.persistence.database_backend import DatabaseBackend

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def test_inspected_proposal_and_decision_are_durable_and_replayable(tmp_path: Path) -> None:
    config = ClientConfiguration(base_dir=tmp_path)
    client = Client(config=config)
    project = await client.create_project(actor="editor", name="recruitment")
    model = await project.create_model(
        actor="editor",
        name="existing",
        kind=ModelKind.OBSERVED,
        description="Recruitment vocabulary.",
    )
    case = await model.propose_definition(
        actor="editor",
        name="ai-system",
        meaning="The existing AI system.",
        body=ConceptDefinition(),
        reason="Author the initial vocabulary.",
        idempotency_key="proposal",
    )
    assert case.status is CaseStatus.PENDING
    approval = AcceptChanges(reason="Approve the inspected definition.")
    preview = await model.preview_decision(case=case, decision=approval)
    assert preview.definition_changes == preview.changes.changes
    assert not preview.blockers
    with pytest.raises(DefinitionNotFoundError):
        _ = await model.get_definition(name="ai-system")
    with pytest.raises(StaleStateError):
        _ = await model.record_decision(
            case=replace(case, reason="Caller modified reason."),
            decision=approval,
            actor="reviewer",
        )
    receipt = await model.record_decision(
        case=case,
        decision=approval,
        actor="reviewer",
        idempotency_key="decision",
    )
    reopened = await Client(config=config).get_project(name=project.name)
    inspected = await reopened.get_model(name=model.info.name)
    concept = await inspected.get_concept(name="ai-system")
    assert concept.id == case.definitions[0].id
    assert concept.decision_ids == (receipt.decision_id,)
    assert (await inspected.get_review_case(case_id=case.id)).status is CaseStatus.RESOLVED
    assert (
        await inspected.record_decision(
            case=case,
            decision=approval,
            actor="reviewer",
            idempotency_key="decision",
        )
        == receipt
    )
    with pytest.raises(IdempotencyConflictError):
        _ = await inspected.record_decision(
            case=case,
            decision=approval,
            actor="other",
            idempotency_key="decision",
        )
    decisions = await inspected.get_review_history(case_id=case.id)
    assert tuple(decision.id for decision in decisions.items) == (receipt.decision_id,)
    revisions = await inspected.get_definition_history(definition_id=concept.id)
    assert revisions.items[0].body == concept.body


async def test_reject_keeps_history_and_releases_only_the_unused_name(tmp_path: Path) -> None:
    project = await Client(config=ClientConfiguration(base_dir=tmp_path)).create_project(
        actor="editor",
        name="recruitment",
    )
    model = await project.create_model(
        actor="editor",
        name="observed",
        kind=ModelKind.OBSERVED,
        description="Reality.",
    )

    async def propose() -> ReviewCase:
        return await model.propose_definition(
            actor="editor",
            name="provider",
            meaning="Proposed business meaning.",
            reason="Start with local vocabulary.",
            body=ConceptDefinition(),
        )

    original = await propose()
    rejection = RejectChanges(reason="This formulation is too broad.")
    assert (
        await model.preview_decision(case=original, decision=rejection)
    ).definition_changes == ()
    _ = await model.record_decision(case=original, decision=rejection, actor="reviewer")
    assert (await model.list_definitions()).items == ()
    replacement = await propose()
    assert replacement.definitions[0].id != original.definitions[0].id
    assert (await model.get_review_history(case_id=original.id)).items[0].action == rejection


async def test_audit_failure_rolls_back_all_review_effects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = await Client(config=ClientConfiguration(base_dir=tmp_path)).create_project(
        actor="editor",
        name="recruitment",
    )
    model = await project.create_model(
        actor="editor",
        name="observed",
        kind=ModelKind.OBSERVED,
        description="Existing meaning.",
    )
    proposed = await model.propose_definition(
        actor="editor",
        name="provider",
        meaning="The named provider.",
        body=ConceptDefinition(),
        reason="Introduce the actor for review.",
    )
    action = AcceptChanges(reason="Approve the inspected actor.")
    append = sqlalchemy_audit_repository.SqlAlchemyAuditRepository.append

    async def fail_audit(
        repository: sqlalchemy_audit_repository.SqlAlchemyAuditRepository, *, record: AuditRecord
    ) -> None:
        if record.action is AuditAction.DECIDE_REVIEW:
            raise RuntimeError("injected audit failure")
        await append(repository, record=record)

    with monkeypatch.context() as replacement:
        replacement.setattr(
            sqlalchemy_audit_repository.SqlAlchemyAuditRepository, "append", fail_audit
        )
        with pytest.raises(RuntimeError, match="injected audit failure"):
            _ = await model.record_decision(
                actor="reviewer",
                case=proposed,
                decision=action,
                idempotency_key="review-actor",
            )

    assert (await model.list_definitions()).items == ()
    assert (await model.get_review_history(case_id=proposed.id)).items == ()
    assert await model.get_review_case(case_id=proposed.id) == proposed
    assert (await project.get_model(name=model.info.name)).info.revision == model.info.revision
    retry = await model.record_decision(
        actor="reviewer",
        case=proposed,
        decision=action,
        idempotency_key="review-actor",
    )
    assert retry.workspace_revision == model.info.revision + 1


@pytest.mark.parametrize("prior", ["1", "9", "10", "11", "12", "13"])
async def test_explicit_schema_upgrade_preserves_existing_workspace(
    tmp_path: Path, prior: str
) -> None:
    config = ClientConfiguration(base_dir=tmp_path)
    original = await Client(config=config).create_project(actor="editor", name="existing")
    path = tmp_path / ".domain-kernel/state.sqlite3"

    def prepare_prior_schema() -> None:
        with closing(sqlite3.connect(database=path)) as connection, connection:
            # Reconstruct the unmarked historical catalog, before SQLite format metadata.
            _ = connection.execute("DROP TABLE dk_record_format")
            _ = connection.execute("PRAGMA application_id=0")
            _ = connection.execute("DROP TABLE dk_discovery_run")
            if prior != "13":
                _ = connection.execute("DROP TABLE dk_review_case_discovery")
                _ = connection.execute("DROP TABLE dk_reconciliation")
            if prior not in {"12", "13"}:
                _ = connection.execute("DROP TABLE dk_extraction")
            if prior in {"1", "9", "10"}:
                _ = connection.execute("DROP TABLE dk_source_excerpt")
            if prior in {"1", "9"}:
                _ = connection.execute("DROP TABLE dk_source_document")
            if prior == "1":
                for sql in (
                    "DROP TABLE dk_source_parsed_payload",
                    "DROP TABLE dk_source_evidence",
                    "DROP TABLE dk_source_copy_intent",
                    "DROP TABLE dk_source_manifest_entry",
                    "DROP TABLE dk_source_manifest",
                    "DROP TABLE dk_source_ingestion",
                    "DROP TABLE dk_source_revision",
                    "DROP TABLE dk_source",
                    "DROP TABLE dk_model_baseline",
                    "DROP TABLE dk_model_dependency",
                    "DROP TABLE dk_model_pack_selection",
                    "DROP TABLE dk_bundle",
                    "DROP TABLE dk_publication",
                    "DROP TABLE dk_validation_report",
                    "DROP TABLE dk_candidate",
                    "DROP TABLE dk_decision",
                    "DROP TABLE dk_review_case_version",
                    "DROP TABLE dk_review_case",
                    "DROP TABLE dk_definition_revision",
                    "DROP TABLE dk_definition",
                ):
                    _ = connection.execute(sql)
            _ = connection.execute("UPDATE dk_schema SET version = ?", (prior,))

    await asyncio.to_thread(prepare_prior_schema)
    client = Client(config=config)
    with pytest.raises(DatabaseSchemaError, match="compatible"):
        _ = await client.get_project(name="existing")
    await SchemaManager(settings=SQLiteSettings(path=path)).upgrade(target_version="14")
    # The explicit alpha upgrade still preserves prior data. It cannot certify WS-1.
    with closing(sqlite3.connect(database=path)) as connection:
        assert connection.execute("SELECT version FROM dk_schema").fetchall() == [("14",)]
        assert connection.execute("SELECT id, name FROM dk_project").fetchall() == [
            (original.id.value, "existing")
        ]
        assert connection.execute("SELECT project_id FROM dk_audit").fetchall() == [
            (original.id.value,)
        ]
    before = path.read_bytes()
    with pytest.raises(DatabaseSchemaError, match="schema version"):
        _ = await client.get_project(name="existing")
    assert path.read_bytes() == before


async def test_typed_relationship_lookup_restores_the_inspected_concept_ids(tmp_path: Path) -> None:
    project = await Client(config=ClientConfiguration(base_dir=tmp_path)).create_project(
        actor="editor",
        name="recruitment",
    )
    model = await project.create_model(
        actor="editor",
        name="observed",
        kind=ModelKind.OBSERVED,
        description="Existing meaning.",
    )
    concept_case = await model.propose_definition(
        actor="editor",
        name="provider",
        meaning="Provider in the recruitment context.",
        body=ConceptDefinition(),
        reason="Introduce an inspected actor.",
    )
    approval = AcceptChanges(reason="Approve the inspected relationship or concept.")
    _ = await model.record_decision(case=concept_case, decision=approval, actor="reviewer")
    provider = await model.get_concept(name="provider")
    relationship = RelationshipDefinition(
        source_concept_id=provider.id,
        target_concept_id=provider.id,
        cardinality=RelationshipCardinality.many_to_many(),
    )
    case = await model.propose_definition(
        actor="editor",
        name="works-with",
        meaning="Providers can work with other providers.",
        body=relationship,
        reason="Record a relationship between providers.",
    )
    _ = await model.record_decision(case=case, decision=approval, actor="reviewer")
    loaded = await model.get_relationship(name="works-with")
    assert loaded.body == relationship
    assert loaded.kind is DefinitionKind.RELATIONSHIP


async def test_edit_introducing_an_endpoint_requires_a_current_preview(
    database_backend: DatabaseBackend,
) -> None:
    config = database_backend.config
    project = await Client(config=config).create_project(actor="editor", name="delivery")
    model = await project.create_model(
        actor="editor", name="orders", kind=ModelKind.PROPOSED, description="Order recipients."
    )
    draft = await model.draft_changes()
    order = draft.add_concept(name="order", meaning="A delivery order.")
    buyer = draft.add_concept(name="buyer", meaning="The buyer.")
    recipient = draft.add_concept(name="recipient", meaning="The recipient.")
    concepts = await model.submit_changes(actor="editor", draft=draft, reason="Define the roles.")
    accept = AcceptChanges(reason="Verified the roles.")
    _ = await model.record_decision(case=concepts, decision=accept, actor="reviewer")
    body = RelationshipDefinition(
        source_concept_id=order,
        target_concept_id=buyer,
        cardinality=RelationshipCardinality.many_to_many(),
    )
    case = await model.propose_definition(
        actor="editor", name="sent-to", meaning="The destination.", body=body, reason="Link roles."
    )
    edit = EditDefinition(
        target=case.definitions[0],
        body=replace(body, target_concept_id=recipient),
        reason="Use the actual recipient.",
    )
    preview = await model.preview_decision(case=case, decision=edit)
    second = await Client(config=config).get_project(name=project.name)
    other = await second.get_model(name=model.info.name)
    revision = await other.draft_changes()
    revision.edit_concept(
        concept=await other.get_concept(concept_id=recipient), meaning="An authorized recipient."
    )
    update = await other.submit_changes(actor="editor", draft=revision, reason="Clarify the role.")
    _ = await other.record_decision(case=update, decision=accept, actor="reviewer")
    with pytest.raises(StaleStateError):
        _ = await model.record_decision(preview=preview, actor="reviewer")
    with pytest.raises(InvalidDecisionError, match="preview"):
        _ = await model.record_decision(case=case, decision=edit, actor="reviewer")
    assert (await other.get_review_case(case_id=case.id)).status is CaseStatus.PENDING
    fresh = await model.preview_decision(case=case, decision=edit)
    assert fresh.closure is not None
    assert (await other.get_definition(definition_id=recipient)) in fresh.closure.definitions
    _ = await model.record_decision(preview=fresh, actor="reviewer")
    assert (await other.get_relationship(name="sent-to")).body.target_concept_id == recipient


async def test_rejection_replays_after_the_last_inspected_endpoint_retires(
    database_backend: DatabaseBackend,
) -> None:
    client = Client(config=database_backend.config)
    project = await client.create_project(actor="editor", name="delivery")
    model = await project.create_model(
        actor="editor", name="orders", kind=ModelKind.OBSERVED, description="Order links."
    )
    concept = await model.propose_definition(
        actor="editor",
        name="order",
        meaning="An order.",
        body=ConceptDefinition(),
        reason="Orders.",
    )
    accept = AcceptChanges(reason="Verified the vocabulary.")
    _ = await model.record_decision(case=concept, decision=accept, actor="reviewer")
    order = await model.get_concept(name="order")
    link = await model.propose_definition(
        actor="editor",
        name="replaces",
        meaning="One order replaces another.",
        body=RelationshipDefinition(
            source_concept_id=order.id,
            target_concept_id=order.id,
            cardinality=RelationshipCardinality.many_to_many(),
        ),
        reason="Track replaced orders.",
    )
    assert link.inspection is not None
    retirement = await model.propose_definition_retirement(
        actor="editor", definition_id=order.id, expected_revision=order.revision, reason="Obsolete."
    )
    _ = await model.record_decision(case=retirement, decision=accept, actor="reviewer")
    refreshed = await model.get_review_case(case_id=link.id)
    assert refreshed.inspection is None
    reject = RejectChanges(reason="Both endpoints have retired.")
    receipt = await model.record_decision(
        case=refreshed, decision=reject, actor="reviewer", idempotency_key="reject"
    )
    if isinstance(database_backend.settings, SQLiteSettings):
        assert (await client.inspect_database()).status == "ready"
    reopened = await (
        await Client(config=database_backend.config).get_project(name="delivery")
    ).get_model(name="orders")
    assert (
        await reopened.record_decision(
            case=refreshed, decision=reject, actor="reviewer", idempotency_key="reject"
        )
        == receipt
    )
    (decision,) = (await reopened.get_review_history(case_id=link.id)).items
    assert decision.id == receipt.decision_id
