"""Canonical bytes are admissible only at their original row coordinates."""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import closing
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk
from domain_kernel import ProposedSupport
from domain_kernel.discovery.domain.snapshots.discovery_run import DiscoveryRun
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from tests.support.discovery.create_discovery_workspace import create_discovery_workspace
from tests.support.discovery.v23_gateway import V23Gateway
from tests.support.modeling.attribution import AUTHOR

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Sample:
    project: dk.Project
    model: dk.Model
    case: dk.ReviewCase
    release: dk.DomainModelBundle
    statement: dk.Statement
    capture: dk.IngestedSource


async def _author(*, client: dk.Client, name: str, version: str) -> _Sample:
    project = await client.create_project(name=name)
    model = await project.create_model(
        name="freight", kind=dk.ModelKind.OBSERVED, description="Delivery terms."
    )
    case = await model.propose_definition(
        support=ProposedSupport(origin=AUTHOR),
        name="fee",
        meaning=f"Charge for {name}.",
        body=dk.ConceptDefinition(),
        reason="Record this charge.",
    )
    _ = await model.record_decision(
        case=case,
        decision=dk.AcceptChanges(reason="Checked."),
        idempotency_key="accept",
    )
    preparation = await model.prepare_publication()
    release = await model.publish(publication=preparation, version=version, reason="Publish terms.")
    statement = dk.Statement(
        text=f"The {name} charge includes delivery.",
        speaker=dk.Person(id=dk.PersonId(value="clerk"), name="Ari", role="Clerk"),
        context="Delivery charges",
        form=dk.StatementForm.QUOTATION,
        intent=dk.StatementIntent.ASSERTION,
    )
    capture = await project.ingest_source(name="terms", source=statement, idempotency_key="ingest")
    return _Sample(
        project=project,
        model=model,
        case=case,
        release=release,
        statement=statement,
        capture=capture,
    )


async def _read(*, client: dk.Client, family: str, sample: _Sample) -> object:
    project = await client.get_project(name="estimate")
    model = await project.get_model(name="freight")
    match family:
        case "review_case" | "decision" | "review_receipt":
            return await _read_review(model=model, family=family, sample=sample)
        case "publication":
            return await model.get_publication(publication_id=sample.release.publication.id)
        case "candidate" | "candidate_review":
            return await model.get_candidate(candidate_id=sample.release.approval.candidate_id)
        case "bundle":
            return await model.get_version(version=sample.release.version)
        case _:
            return await _read_source(project=project, family=family, sample=sample)


async def _read_review(*, model: dk.Model, family: str, sample: _Sample) -> object:
    if family == "review_case":
        return await model.get_review_case(case_id=sample.case.id)
    if family == "decision":
        return await model.get_review_history(case_id=sample.case.id)
    return await model.record_decision(
        case=sample.case,
        decision=dk.AcceptChanges(reason="Checked."),
        idempotency_key="accept",
    )


async def _read_source(*, project: dk.Project, family: str, sample: _Sample) -> object:
    match family:
        case "source":
            return await project.get_source(name="terms")
        case "source_revision":
            return await project.get_source_revision(
                source_id=sample.capture.source_id, revision_id=sample.capture.revision_id
            )
        case "source_ingestion":
            return await project.ingest_source(
                name="terms", source=sample.statement, idempotency_key="ingest"
            )
        case "evidence" | "parsed_payload":
            return await project.get_evidence(evidence=sample.capture.evidence[0])
        case _:
            raise AssertionError(family)


async def _check_refusals(*, path: Path, client: dk.Client, family: str) -> None:
    before = await asyncio.to_thread(path.read_bytes)
    report = await client.inspect_database()
    assert report.code == "database_record"
    assert report.record_family == family
    assert report.record_id is not None
    with pytest.raises(dk.DatabaseCompatibilityError) as refused:
        _ = await client.create_project(name="forbidden")
    assert refused.value.inspection == report
    with pytest.raises(dk.DatabaseCompatibilityError) as initialize:
        await client.initialize_database()
    assert initialize.value.inspection == report
    assert before == await asyncio.to_thread(path.read_bytes)


@pytest.mark.parametrize(
    ("family", "table", "column", "condition"),
    [
        ("review_case", "review_case_version", "content", " AND version=2"),
        ("decision", "decision", "content", ""),
        ("review_receipt", "decision", "receipt", ""),
        ("candidate", "candidate", "candidate", ""),
        ("candidate_review", "candidate", "review", ""),
        ("publication", "publication", "data", ""),
        ("bundle", "bundle", "data", ""),
        ("source", "source", "data", ""),
        ("source_revision", "source_revision", "data", ""),
        ("source_ingestion", "source_ingestion", "data", ""),
        ("evidence", "source_evidence", "data", ""),
        ("parsed_payload", "source_parsed_payload", "data", ""),
    ],
)
async def test_other_project_payload_refused_on_warm_and_cold_clients(
    tmp_path: Path, family: str, table: str, column: str, condition: str
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(actor="writer", config=config)
    target = await _author(client=writer, name="estimate", version="1.0.0")
    donor = await _author(client=writer, name="actual", version="2.0.0")
    _ = await writer.create_project(name="warm")
    assert (await writer.inspect_database()).status == "ready"
    _ = await _read(client=writer, family=family, sample=target)
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert (
            conn.execute(
                f"""UPDATE dk_{table} SET {column}=(SELECT {column} FROM dk_{table}
                  WHERE project_id=?{condition}) WHERE project_id=?{condition}""",  # noqa: S608 - Fixed test parameters only.
                (donor.project.id.value, target.project.id.value),
            ).rowcount
            == 1
        )
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    before = await asyncio.to_thread(path.read_bytes)
    for reader in (writer, dk.Client(actor="writer", config=config)):
        with pytest.raises(dk.DatabaseCompatibilityError) as error:
            _ = await _read(client=reader, family=family, sample=target)
        assert error.value.record_family == family
        await _check_refusals(path=path, client=reader, family=family)
        assert await asyncio.to_thread(path.read_bytes) == before


@pytest.mark.parametrize(
    "change", ["digest", "tag", "store", "group", "revision", "resource", "legacy"]
)
async def test_audit_artifact_must_match_its_tag_and_metadata(tmp_path: Path, change: str) -> None:
    client = dk.Client(actor="writer", config=dk.ClientConfiguration(base_dir=tmp_path))
    sample = await _author(client=client, name="estimate", version="1.0.0")
    _ = await sample.model.export(
        bundle=sample.release,
        store="artifacts",
        path="terms.json",
        idempotency_key="export",
    )
    _ = await client.create_project(name="warm")
    assert (await client.inspect_database()).status == "ready"
    path = tmp_path / ".domain-kernel/state.sqlite3"
    changes = {
        "digest": "UPDATE dk_audit_effect SET content_hash=? WHERE kind='artifact-record'",
        "tag": "UPDATE dk_audit_effect SET kind=? WHERE kind='artifact-record'",
        "store": "UPDATE dk_audit_effect SET store=? WHERE kind='artifact-record'",
        "group": """UPDATE dk_audit_effect SET "group"=?
            WHERE kind='artifact-record' AND "group"='after'""",
        "revision": "UPDATE dk_audit_effect SET revision=? WHERE kind='artifact-record'",
        "resource": "UPDATE dk_audit_effect SET kind=? WHERE kind='artifact-record'",
        "legacy": "UPDATE dk_audit_effect SET kind=? WHERE kind='artifact-record'",
    }
    replacements: dict[str, str | int] = {
        "digest": "sha256:" + "0" * 64,
        "revision": 8,
        "resource": "DefinitionId",
        "legacy": "artifact",
    }
    value = replacements.get(change, "unknown-effect")
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert conn.execute(changes[change], (value,)).rowcount > 0
    with pytest.raises(dk.DatabaseCompatibilityError):
        _ = await sample.model.get_audit_history()
    await _check_refusals(path=path, client=client, family="audit_artifact")


@pytest.mark.parametrize(
    ("table", "change"),
    [
        ("project", "UPDATE dk_project SET created_at=?"),
        ("project", "UPDATE dk_project SET display_name=substr(?,1,0)"),
        ("model", "UPDATE dk_model SET revision=?"),
        ("model", "UPDATE dk_model SET kind=?"),
        ("audit", "UPDATE dk_audit SET action=?"),
    ],
)
async def test_invalid_catalog_values_do_not_escape(
    tmp_path: Path, table: str, change: str
) -> None:
    client = dk.Client(actor="writer", config=dk.ClientConfiguration(base_dir=tmp_path))
    project = await client.create_project(name="estimate")
    _ = await project.create_model(
        name="fees",
        kind=dk.ModelKind.OBSERVED,
        description="Terms.",
    )
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert conn.execute(change, ("private-marker",)).rowcount > 0
    before = await asyncio.to_thread(path.read_bytes)
    operations = {
        "project": client.list_projects,
        "model": project.list_models,
        "audit": project.get_audit_history,
    }
    with pytest.raises(dk.DatabaseCompatibilityError) as error:
        _ = await operations[table]()
    assert "private-marker" not in repr(error.value.inspection)
    assert (await client.inspect_database()).code == "database_format"
    with pytest.raises(dk.DatabaseCompatibilityError):
        _ = await client.create_project(name="forbidden")
    assert before == await asyncio.to_thread(path.read_bytes)


async def test_alignment_lookup_is_bound_to_the_requested_draft(tmp_path: Path) -> None:
    model, source = await create_discovery_workspace(path=tmp_path, gateway=V23Gateway())
    first = await model.discover(sources=(source,))
    second = await model.discover(sources=(source,))
    assert first.reconciliation_id is not None
    assert second.reconciliation_id is not None
    assert first.reconciliation_id != second.reconciliation_id
    config = dk.ClientConfiguration(base_dir=tmp_path)
    client = dk.Client(actor="editor", config=config)
    _ = await client.create_project(name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert (
            conn.execute(
                """UPDATE dk_reconciliation
                SET content=(SELECT content FROM dk_reconciliation WHERE id=?) WHERE id=?""",
                (second.reconciliation_id.value, first.reconciliation_id.value),
            ).rowcount
            == 1
        )
    await _check_refusals(path=path, client=client, family="alignment")
    for reader in (client, dk.Client(actor="editor", config=config)):
        project = await reader.get_project(name="recruitment")
        target = await project.get_model(name="locators")
        with pytest.raises(dk.DatabaseCompatibilityError) as error:
            _ = await target.get_alignment(alignment_id=first.reconciliation_id)
        assert error.value.record_family == "alignment"
        assert error.value.record_id == first.reconciliation_id.value


async def test_pending_case_listing_checks_identity_within_one_model(tmp_path: Path) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    client = dk.Client(actor="writer", config=config)
    sample = await _author(client=client, name="estimate", version="1.0.0")
    first, second = [
        await sample.model.propose_definition(
            support=ProposedSupport(origin=AUTHOR),
            name=name,
            meaning=f"The {name} charge.",
            body=dk.ConceptDefinition(),
            reason="Check the charge.",
        )
        for name in ("estimated", "actual")
    ]
    _ = await client.create_project(name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert (
            conn.execute(
                """UPDATE dk_review_case_version SET content=(
                SELECT content FROM dk_review_case_version WHERE identity=? AND version=1
            ) WHERE identity=? AND version=1""",
                (second.id.value, first.id.value),
            ).rowcount
            == 1
        )
    await _check_refusals(path=path, client=client, family="review_case")
    for reader in (client, dk.Client(actor="writer", config=config)):
        project = await reader.get_project(name="estimate")
        model = await project.get_model(name="freight")
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await model.list_review_cases()
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await model.get_review_case(case_id=first.id)


@pytest.mark.parametrize(
    ("change", "family"),
    [
        ("UPDATE dk_definition SET name='tax' WHERE name='fee'", "definition"),
        ("UPDATE dk_definition SET current_revision=0", "definition"),
        ("UPDATE dk_definition SET status='proposed'", "definition"),
        ("UPDATE dk_review_case SET version=1, status='pending'", "review_case"),
        ("UPDATE dk_review_case SET status='pending'", "review_case"),
        ("UPDATE dk_review_case SET kind='unknown'", "review_case"),
    ],
)
async def test_lookup_heads_must_match_latest_versions(
    tmp_path: Path, change: str, family: str
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(actor="writer", config=config)
    sample = await _author(client=writer, name="estimate", version="1.0.0")
    _ = await writer.create_project(name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert conn.execute(change).rowcount == 1
    await _check_refusals(path=path, client=writer, family=family)
    for reader in (writer, dk.Client(actor="writer", config=config)):
        project = await reader.get_project(name="estimate")
        model = await project.get_model(name="freight")
        if family == "review_case":
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await model.list_review_cases()
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await model.get_review_case(case_id=sample.case.id)
        else:
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await model.list_definitions()
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await model.get_definition(name="tax" if "tax" in change else "fee")


async def test_wrong_decision_pointer_cannot_redirect_an_identical_retry(tmp_path: Path) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(actor="writer", config=config)
    sample = await _author(client=writer, name="estimate", version="1.0.0")
    other = await sample.model.propose_definition(
        support=ProposedSupport(origin=AUTHOR),
        name="tax",
        meaning="Tax charge.",
        body=dk.ConceptDefinition(),
        reason="Check tax.",
    )
    receipt = await sample.model.record_decision(
        case=other,
        decision=dk.AcceptChanges(reason="Checked."),
        idempotency_key="second",
    )
    _ = await writer.create_project(name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert (
            conn.execute(
                """UPDATE dk_operation SET result_id=?
            WHERE operation='decide_review' AND request_key='accept'""",
                (receipt.decision_id.value,),
            ).rowcount
            == 1
        )
    for reader in (writer, dk.Client(actor="writer", config=config)):
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await _read(client=reader, sample=sample, family="review_receipt")
        await _check_refusals(path=path, client=reader, family="decision")


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE dk_audit SET actor=''",
        "UPDATE dk_audit SET parent_id=id",
        "UPDATE dk_audit SET reason=''",
        "UPDATE dk_audit_effect SET identity='' WHERE kind='ProjectId'",
        "UPDATE dk_audit_effect SET identity='foreign' WHERE kind='ModelId'",
        "UPDATE dk_audit_effect SET revision=-1 WHERE kind='ProjectId'",
        "UPDATE dk_audit_effect SET content_hash='private-marker' WHERE kind='ModelId'",
        """UPDATE dk_audit SET outcome='failed' WHERE number IN
       (SELECT event FROM dk_audit_effect WHERE kind='artifact-record' AND "group"='after')""",
    ],
)
async def test_audit_metadata_is_checked_on_scoped_reads_and_before_writes(
    tmp_path: Path, change: str
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    client = dk.Client(actor="writer", config=config)
    sample = await _author(client=client, name="estimate", version="1.0.0")
    _ = await sample.model.export(
        bundle=sample.release,
        store="artifacts",
        path="terms.json",
        idempotency_key="export",
    )
    _ = await client.create_project(name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert conn.execute(change).rowcount > 0
    before = await asyncio.to_thread(path.read_bytes)
    for reader in (client, dk.Client(actor="writer", config=config)):
        project = await reader.get_project(name="estimate")
        with pytest.raises(dk.DatabaseCompatibilityError) as error:
            _ = await project.get_audit_history()
        assert "private-marker" not in repr(error.value.inspection)
        report = await reader.inspect_database()
        assert report.code == "database_format"
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await reader.create_project(name="forbidden")
        assert before == await asyncio.to_thread(path.read_bytes)


@pytest.mark.parametrize(
    ("family", "table", "column", "field"),
    [
        ("review_case", "review_case_version", "content", "definitions"),
        ("decision", "decision", "content", "applied_changes"),
        ("candidate", "candidate", "candidate", "content"),
        ("candidate", "candidate", "candidate", "decision_summaries"),
        ("candidate_review", "candidate", "review", "content_hash"),
        ("publication", "publication", "data", "candidate.fields.content"),
        ("bundle", "bundle", "data", "publication.fields.candidate.fields.content"),
    ],
)
async def test_foreign_nested_records_cannot_hide_behind_the_right_outer_id(
    tmp_path: Path, family: str, table: str, column: str, field: str
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(actor="writer", config=config)
    target = await _author(client=writer, name="estimate", version="1.0.0")
    donor = await _author(client=writer, name="actual", version="2.0.0")
    _ = await writer.create_project(name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    selector = "$.record.fields." + field
    current = " AND version=2" if family == "review_case" else ""
    with closing(sqlite3.connect(database=path)) as conn, conn:
        # Swapping empty private histories would leave the record unchanged.
        assert conn.execute(
            f"""SELECT COUNT(DISTINCT json_extract(CAST({column} AS TEXT), ?))
                FROM dk_{table} WHERE 1{current}""",  # noqa: S608 - Fixed test parameters only.
            (selector,),
        ).fetchall() == [(2,)]
        assert (
            conn.execute(
                f"""UPDATE dk_{table} SET {column}=CAST(json_replace(CAST({column} AS TEXT), ?,
                json((SELECT json_extract(CAST({column} AS TEXT), ?) FROM dk_{table}
                    WHERE project_id=?{current}))) AS BLOB) WHERE project_id=?{current}""",  # noqa: S608 - Fixed test parameters only.
                (selector, selector, donor.project.id.value, target.project.id.value),
            ).rowcount
            == 1
        )
    await _check_refusals(path=path, client=writer, family=family)
    with pytest.raises(dk.DatabaseCompatibilityError) as invalid:
        _ = await _read(
            client=dk.Client(actor="writer", config=config), family=family, sample=target
        )
    assert invalid.value.record_family == family


@pytest.mark.parametrize("damage", ["effects", "audit_digest", "missing_audit"])
async def test_decision_history_requires_its_own_audit_effect(tmp_path: Path, damage: str) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(actor="writer", config=config)
    project = await writer.create_project(name="rules")
    model = await project.create_model(
        name="charges", kind=dk.ModelKind.OBSERVED, description="Delivery terms."
    )
    decisions: list[dk.DecisionRecord] = []
    for name in ("estimate", "actual"):
        case = await model.propose_definition(
            support=ProposedSupport(origin=AUTHOR),
            name=name,
            meaning=f"The {name} amount.",
            body=dk.ConceptDefinition(),
            reason="Check.",
        )
        _ = await model.record_decision(case=case, decision=dk.AcceptChanges(reason="Checked."))
        (decision,) = (await model.get_review_history(case_id=case.id)).items
        decisions.append(decision)
    original, donor = decisions
    _ = await writer.create_project(name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        if damage == "effects":
            changed = replace(original, applied_changes=donor.applied_changes)
            _ = conn.execute(
                "UPDATE dk_decision SET content=? WHERE id=?",
                (RecordCodec.encode(value=changed), original.id.value),
            )
        elif damage == "audit_digest":
            _ = conn.execute(
                "UPDATE dk_audit_effect SET content_hash=? WHERE kind='DecisionId' AND identity=?",
                ("sha256:" + "0" * 64, original.id.value),
            )
        else:
            _ = conn.execute(
                "DELETE FROM dk_audit_effect WHERE kind='DecisionId' AND identity=?",
                (original.id.value,),
            )
        assert conn.execute("SELECT changes()").fetchone() == (1,)

    for reader in (writer, dk.Client(actor="writer", config=config)):
        await _check_refusals(path=path, client=reader, family="decision")
        current = await (await reader.get_project(name="rules")).get_model(name="charges")
        assert (await current.get_review_history(case_id=donor.case_id)).items == (donor,)
        with pytest.raises(dk.DatabaseCompatibilityError) as invalid:
            _ = await current.get_review_history(case_id=original.case_id)
        assert invalid.value.record_id == original.id.value
        assert invalid.value.inspection == await reader.inspect_database()


@pytest.mark.parametrize(
    ("family", "statement"),
    [
        ("decision", "UPDATE dk_decision SET content=CAST(X'6d61726b6572ff' AS TEXT)"),
        (
            "review_case",
            "UPDATE dk_review_case_version SET content=CAST(X'6d61726b6572ff' AS TEXT)",
        ),
        ("project", "UPDATE dk_project SET created_at=CAST(X'6d61726b6572ff' AS TEXT)"),
    ],
)
async def test_invalid_text_does_not_expose_driver_messages(
    tmp_path: Path, family: str, statement: str
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    client = dk.Client(actor="other", config=config)
    sample = await _author(client=client, name="estimate", version="1.0.0")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert conn.execute(statement).rowcount > 0
    before = await asyncio.to_thread(path.read_bytes)
    with pytest.raises(dk.DatabaseCompatibilityError) as failure:
        _ = await _read(client=client, family=family, sample=sample)
    assert "marker" not in repr(failure.value.inspection)
    assert (await client.inspect_database()).status == "incompatible"
    with pytest.raises(dk.DatabaseCompatibilityError):
        _ = await client.create_project(name="forbidden")
    assert before == await asyncio.to_thread(path.read_bytes)


async def test_ingestion_requires_at_least_one_completed_owner(tmp_path: Path) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(actor="writer", config=config)
    _ = await create_discovery_workspace(path=tmp_path, gateway=None)
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        # A legacy revision request and the original ingestion can share a receipt.
        assert (
            conn.execute(
                """INSERT INTO dk_operation
                (project_id, model_key, operation, request_key, request_hash,
                 result_kind, result_id)
                SELECT project_id, model_key, 'ingest_source_revision', 'alias', request_hash,
                       'source_ingestion', result_id
                FROM dk_operation WHERE operation='ingest_source'"""
            ).rowcount
            == 1
        )
    assert (await writer.inspect_database()).status == "ready"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert (
            conn.execute("DELETE FROM dk_operation WHERE operation='ingest_source'").rowcount == 1
        )
    _ = await writer.create_project(name="warm")
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert (
            conn.execute(
                "UPDATE dk_operation SET result_id=NULL, result_kind=NULL WHERE request_key='alias'"
            ).rowcount
            == 1
        )

    for reader in (writer, dk.Client(actor="writer", config=config)):
        await _check_refusals(path=path, client=reader, family="source_ingestion")


@pytest.mark.parametrize("operation", ["propose_change", "decide_review", "ingest_source"])
@pytest.mark.parametrize("damage", ["redirect", "swap", "blank", "request"])
async def test_durable_outcome_links_cannot_be_redirected(
    tmp_path: Path, operation: str, damage: str
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(actor="writer", config=config)
    project = await writer.create_project(name="rules")
    model = await project.create_model(
        name="charges", kind=dk.ModelKind.OBSERVED, description="Delivery terms."
    )

    async def author(name: str) -> None:
        case = await model.propose_definition(
            support=ProposedSupport(origin=AUTHOR),
            name=name,
            meaning=f"The {name} amount.",
            body=dk.ConceptDefinition(),
            reason="Check.",
            idempotency_key=name,
        )
        _ = await model.record_decision(
            case=case,
            decision=dk.AcceptChanges(reason="Checked."),
            idempotency_key=name,
        )
        _ = await project.ingest_source(
            name=name,
            source=dk.Statement(
                text=f"Record {name}.",
                speaker=dk.Person(id=dk.PersonId(value="clerk"), name="Ari", role="Clerk"),
                context="Delivery charges",
                form=dk.StatementForm.QUOTATION,
                intent=dk.StatementIntent.ASSERTION,
            ),
            idempotency_key=name,
        )

    await author("estimate")
    await author("actual")
    await author("estimate")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    changes = {
        "swap": """WITH pair AS MATERIALIZED (
                SELECT request_key, result_id FROM dk_operation WHERE operation=?1
            )
            UPDATE dk_operation SET result_id=(SELECT result_id FROM pair
                WHERE pair.request_key<>dk_operation.request_key)
            WHERE operation=?1""",
        "redirect": """UPDATE dk_operation SET result_id=(SELECT result_id FROM dk_operation
            WHERE operation=?1 AND request_key='actual')
            WHERE operation=?1 AND request_key='estimate'""",
        "blank": """UPDATE dk_operation SET result_id=''
            WHERE operation=? AND request_key='estimate'""",
        "request": """UPDATE dk_operation SET request_key=''
            WHERE operation=? AND request_key='estimate'""",
    }
    with closing(sqlite3.connect(database=path)) as conn, conn:
        _ = conn.execute(changes[damage], (operation,))
        assert conn.execute("SELECT changes()").fetchone() == (2 if damage == "swap" else 1,)
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    before = await asyncio.to_thread(path.read_bytes)
    with pytest.raises(dk.DatabaseCompatibilityError):
        await author("estimate")
    reader = dk.Client(actor="writer", config=config)
    assert (await reader.inspect_database()).status == "incompatible"
    with pytest.raises(dk.DatabaseCompatibilityError):
        _ = await reader.create_project(name="forbidden")
    assert before == await asyncio.to_thread(path.read_bytes)


@pytest.mark.parametrize("damage", ["redirect", "swap", "actor", "digest", "outcome"])
async def test_blocked_preparation_cannot_replay_another_publication(
    tmp_path: Path, damage: str
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(actor="writer", config=config)
    project = await writer.create_project(name="rules")
    model = await project.create_model(
        name="charges", kind=dk.ModelKind.OBSERVED, description="Delivery terms."
    )
    case = await model.propose_definition(
        support=ProposedSupport(origin=AUTHOR),
        name="fee",
        meaning="Shipping fee.",
        body=dk.ConceptDefinition(),
        reason="Check.",
    )
    editor = dk.Client(actor="editor", config=config)
    inspecting = await (await editor.get_project(name="rules")).get_model(name="charges")
    with pytest.raises(dk.PublicationBlockedError) as error:
        _ = await inspecting.prepare_publication(idempotency_key="blocked")
    blocked = error.value.publication
    assert blocked is not None
    assert not blocked.ready
    _ = await model.record_decision(case=case, decision=dk.AcceptChanges(reason="Checked."))
    ready = await model.prepare_publication(idempotency_key="ready")
    assert ready.ready
    with pytest.raises(dk.PublicationBlockedError) as retry:
        _ = await inspecting.prepare_publication(idempotency_key="blocked")
    assert retry.value.publication == blocked
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        if damage in {"redirect", "swap"}:
            assert (
                conn.execute(
                    "UPDATE dk_operation SET result_id=? WHERE result_id=?",
                    (ready.id.value, blocked.id.value),
                ).rowcount
                == 1
            )
            if damage == "swap":
                assert (
                    conn.execute(
                        "UPDATE dk_operation SET result_id=? WHERE request_key='ready'",
                        (blocked.id.value,),
                    ).rowcount
                    == 1
                )
        elif damage == "digest":
            assert (
                conn.execute(
                    "UPDATE dk_audit_effect SET content_hash=? WHERE identity=?",
                    ("sha256:" + "0" * 64, blocked.id.value),
                ).rowcount
                == 1
            )
        elif damage == "actor":
            assert (
                conn.execute("UPDATE dk_audit SET actor='other' WHERE actor='editor'").rowcount == 1
            )
        else:
            assert (
                conn.execute(
                    "UPDATE dk_audit SET outcome='succeeded' WHERE actor='editor'"
                ).rowcount
                == 1
            )
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    for reader in (editor, dk.Client(actor="editor", config=config)):
        await _check_refusals(path=path, client=reader, family="publication")
        current = await (await reader.get_project(name="rules")).get_model(name="charges")
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.prepare_publication(idempotency_key="blocked")


@pytest.mark.parametrize("pin", ["baseline", "dependency"])
@pytest.mark.parametrize("digest", ["private-marker", "sha256:" + "0" * 64])
async def test_model_pins_must_match_the_registered_release(
    tmp_path: Path, pin: str, digest: str
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(actor="writer", config=config)
    sample = await _author(client=writer, name="estimate", version="1.0.0")
    _ = await sample.project.create_model(
        name="terms",
        kind=dk.ModelKind.PROPOSED,
        description="Delivery terms.",
        copy_from=sample.release if pin == "baseline" else None,
        dependencies=[sample.release.model_version] if pin == "dependency" else (),
    )
    assert (await writer.inspect_database()).status == "ready"
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        statement = (
            "UPDATE dk_model_baseline SET content_hash=?"
            if pin == "baseline"
            else "UPDATE dk_model_dependency SET content_hash=?"
        )
        assert conn.execute(statement, (digest,)).rowcount == 1
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    for reader in (writer, dk.Client(actor="writer", config=config)):
        project = await reader.get_project(name="estimate")
        with pytest.raises(dk.DatabaseCompatibilityError) as refused:
            _ = await project.get_model(name="terms")
        assert "private-marker" not in str(refused.value)
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await project.list_models()
        await _check_refusals(path=path, client=reader, family="bundle")


@pytest.mark.parametrize("selector", ["run", "alignment", "missing"])
async def test_discovery_selector_must_match_the_current_case(
    tmp_path: Path, selector: str
) -> None:
    model, source = await create_discovery_workspace(path=tmp_path, gateway=V23Gateway())
    first = await model.discover(sources=(source,))
    second = await model.discover(sources=(source,))
    assert first.reconciliation_id is not None
    assert second.reconciliation_id is not None
    original = await model.list_review_cases(run_id=first.id)
    assert original.items
    assert all(case.run_id == first.id for case in original.items)
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(actor="editor", config=config)
    _ = await writer.create_project(name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        if selector == "alignment":
            assert (
                conn.execute(
                    "UPDATE dk_review_case_discovery SET alignment_id=? WHERE alignment_id=?",
                    (second.reconciliation_id.value, first.reconciliation_id.value),
                ).rowcount
                > 0
            )
        elif selector == "run":
            assert (
                conn.execute(
                    "UPDATE dk_review_case_discovery SET run_id=? WHERE run_id=?",
                    (second.id.value, first.id.value),
                ).rowcount
                > 0
            )
        else:
            assert (
                conn.execute(
                    "DELETE FROM dk_review_case_discovery WHERE run_id=?", (first.id.value,)
                ).rowcount
                > 0
            )
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    for reader in (writer, dk.Client(actor="editor", config=config)):
        project = await reader.get_project(name="recruitment")
        current = await project.get_model(name="locators")
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await current.list_review_cases(
                run_id=second.id if selector == "run" else None,
                reconciliation_id=second.reconciliation_id if selector == "alignment" else None,
            )
        await _check_refusals(path=path, client=reader, family="review_case")


@pytest.mark.parametrize("operation", ["prepare_publication", "publish"])
async def test_release_cannot_lose_its_exact_invocation(tmp_path: Path, operation: str) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(config=config)
    sample = await _author(client=writer, name="estimate", version="1.0.0")
    assert await sample.model.get_version(version="1.0.0") == sample.release
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        assert (
            conn.execute(
                "UPDATE dk_operation SET request_hash=? WHERE operation=?",
                ("sha256:" + "0" * 64, operation),
            ).rowcount
            == 1
        )
    for reader in (writer, dk.Client(config=config)):
        await _check_refusals(
            path=path,
            client=reader,
            family="publication" if operation == "prepare_publication" else "bundle",
        )


@pytest.mark.parametrize("change", ["ids", "results", "keys", "unbound", "original"])
async def test_exact_preparation_key_for_identical_actor_and_intent(
    tmp_path: Path, change: str
) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(actor="editor", config=config)
    project = await writer.create_project(name="rules")
    model = await project.create_model(
        name="charges", kind=dk.ModelKind.OBSERVED, description="Delivery terms."
    )
    case = await model.propose_definition(
        support=ProposedSupport(origin=AUTHOR),
        name="fee",
        meaning="Shipping fee.",
        body=dk.ConceptDefinition(),
        reason="Check.",
    )
    with pytest.raises(dk.PublicationBlockedError) as error:
        _ = await model.prepare_publication(idempotency_key="early")
    original = error.value.publication
    assert original is not None
    _ = await model.record_decision(case=case, decision=dk.AcceptChanges(reason="Checked."))
    ready = await model.prepare_publication(idempotency_key="late")
    assert ready.ready
    assert ready.id != original.id
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        pair: list[tuple[str, str, str, str | None]] = conn.execute(
            """SELECT request_key, request_hash, result_id, result_version FROM dk_operation
            WHERE operation='prepare_publication' ORDER BY request_key"""
        ).fetchall()
        early, late = pair
        assert early[1] == late[1]
        assert (early[2], late[2]) == (original.id.value, ready.id.value)
        if change in {"ids", "results"}:
            for target, donor in ((early, late), (late, early)):
                assert (
                    conn.execute(
                        "UPDATE dk_operation SET result_id=?,result_version=? WHERE request_key=?",
                        (donor[2], donor[3] if change == "results" else target[3], target[0]),
                    ).rowcount
                    == 1
                )
        elif change == "keys":
            assert (
                conn.execute(
                    "UPDATE dk_operation SET request_key='wrong' WHERE request_key='early'"
                ).rowcount
                == 1
            )
        elif change == "unbound":
            assert (
                conn.execute(
                    "UPDATE dk_operation SET result_version=NULL WHERE request_key='early'"
                ).rowcount
                == 1
            )
        else:
            # Reproduce the exact original WS-1 completion representation.
            assert conn.execute(
                """UPDATE dk_operation SET result_kind='publication', result_version=NULL
                   WHERE operation='prepare_publication'"""
            ).rowcount == len(pair)
    before = path.read_bytes()
    for reader in (writer, dk.Client(actor="editor", config=config)):
        current = await (await reader.get_project(name="rules")).get_model(name="charges")
        if change == "original":
            assert (await reader.inspect_database()).status == "ready"
            with pytest.raises(dk.PublicationBlockedError) as prior:
                _ = await current.prepare_publication(idempotency_key="early")
            assert prior.value.publication == original
            assert await current.prepare_publication(idempotency_key="late") == ready
        else:
            await _check_refusals(path=path, client=reader, family="publication")
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await current.prepare_publication(idempotency_key="early")
        assert path.read_bytes() == before


@pytest.mark.parametrize("damage", ["delete", "clear"])
async def test_release_requires_a_completed_owner(tmp_path: Path, damage: str) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    writer = dk.Client(config=config)
    sample = await _author(client=writer, name="estimate", version="1.0.0")
    assert await sample.model.get_version(version="1.0.0") == sample.release
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        sql = (
            "DELETE FROM dk_operation WHERE operation='publish'"
            if damage == "delete"
            else """UPDATE dk_operation SET result_id=NULL,result_version=NULL,result_kind=NULL
                    WHERE operation='publish'"""
        )
        assert conn.execute(sql).rowcount == 1
    for reader in (writer, dk.Client(config=config)):
        await _check_refusals(path=path, client=reader, family="bundle")


@pytest.mark.parametrize(
    "damage", ["swap", "missing_result", "missing_request", "legacy_swap", "prompt", "outputs"]
)
async def test_discovery_retry_cannot_return_a_different_run(tmp_path: Path, damage: str) -> None:
    model, source = await create_discovery_workspace(path=tmp_path, gateway=V23Gateway())

    async def discover(target: dk.Model, name: str) -> dk.DiscoveryResult:
        return await target.discover(
            sources=(source,),
            idempotency_key=name,
            additional_instructions="Keep all terms for " + name + ".",
        )

    first = await discover(model, "first")
    second = await discover(model, "second")
    assert first.id != second.id
    assert (await discover(model, "first")).id == first.id
    config = dk.ClientConfiguration(base_dir=tmp_path, model_gateway=V23Gateway())
    writer = dk.Client(actor="writer", config=config)
    _ = await writer.create_project(name="warm")
    path = tmp_path / ".domain-kernel/state.sqlite3"
    with closing(sqlite3.connect(database=path)) as conn, conn:
        if damage == "missing_result":
            assert (
                conn.execute("DELETE FROM dk_discovery_run WHERE id=?", (first.id.value,)).rowcount
                == 1
            )
        elif damage == "missing_request":
            assert (
                conn.execute(
                    "DELETE FROM dk_operation WHERE operation='discover' AND request_key='first'"
                ).rowcount
                == 1
            )
        elif damage in {"prompt", "outputs"}:
            rows: list[tuple[bytes]] = conn.execute(
                "SELECT content FROM dk_discovery_run WHERE id=?", (first.id.value,)
            ).fetchall()
            ((content,),) = rows
            original = RecordCodec.decode(content=content, expected=DiscoveryRun)
            assert original.snapshot == first
            assert first.prompt != second.prompt
            assert first.discovery_id != second.discovery_id
            changed = (
                replace(first, prompt=second.prompt)
                if damage == "prompt"
                else replace(
                    first,
                    discovery_id=second.discovery_id,
                    reconciliation_id=second.reconciliation_id,
                )
            )
            assert (
                conn.execute(
                    "UPDATE dk_discovery_run SET content=? WHERE id=?",
                    (RecordCodec.encode(value=replace(original, snapshot=changed)), first.id.value),
                ).rowcount
                == 1
            )
        else:
            if damage == "legacy_swap":
                assert conn.execute(
                    """UPDATE dk_operation SET result_kind='discovery_run',result_version=NULL
                    WHERE operation='discover'"""
                ).rowcount == len((first, second))
            for key, donor in (("first", second), ("second", first)):
                assert (
                    conn.execute(
                        """UPDATE dk_operation SET result_id=?
                           WHERE operation='discover' AND request_key=?""",
                        (donor.id.value, key),
                    ).rowcount
                    == 1
                )
    for reader in (writer, dk.Client(actor="writer", config=config)):
        await _check_refusals(path=path, client=reader, family="discovery_run")
        project = await reader.get_project(name="recruitment")
        current = await project.get_model(name="locators")
        if damage != "missing_result":
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await current.get_discovery_run(run_id=first.id)
            with pytest.raises(dk.DatabaseCompatibilityError):
                _ = await current.list_discovery_runs()
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await discover(current, "first")
