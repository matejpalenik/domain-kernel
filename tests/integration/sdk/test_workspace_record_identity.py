"""Canonical bytes are admissible only at their original row coordinates."""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

import domain_kernel as dk
from tests.support.discovery.create_discovery_workspace import create_discovery_workspace
from tests.support.discovery.v23_gateway import V23Gateway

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
    project = await client.create_project(actor="writer", name=name)
    model = await project.create_model(
        actor="writer", name="freight", kind=dk.ModelKind.OBSERVED, description="Delivery terms."
    )
    case = await model.propose_definition(
        actor="writer",
        name="fee",
        meaning=f"Charge for {name}.",
        body=dk.ConceptDefinition(),
        reason="Record this charge.",
    )
    _ = await model.decide_review(
        actor="reviewer", case=case, decision=dk.Accept(reason="Checked."), idempotency_key="accept"
    )
    preparation = await model.prepare_publication(actor="publisher")
    release = await model.publish(
        publication=preparation, actor="publisher", version=version, reason="Publish terms."
    )
    statement = dk.Statement(
        text=f"The {name} charge includes delivery.",
        speaker=dk.Person(id=dk.PersonId(value="clerk"), name="Ari", role="Clerk"),
        context="Delivery charges",
        form=dk.StatementForm.QUOTATION,
        intent=dk.StatementIntent.ASSERTION,
    )
    capture = await project.ingest_source(
        actor="writer", name="terms", source=statement, idempotency_key="ingest"
    )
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
    return await model.decide_review(
        actor="reviewer",
        case=sample.case,
        decision=dk.Accept(reason="Checked."),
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
                actor="writer", name="terms", source=sample.statement, idempotency_key="ingest"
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
        _ = await client.create_project(actor="other", name="forbidden")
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
    writer = dk.Client(config=config)
    target = await _author(client=writer, name="estimate", version="1.0.0")
    donor = await _author(client=writer, name="actual", version="2.0.0")
    _ = await writer.create_project(actor="writer", name="warm")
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
    for reader in (writer, dk.Client(config=config)):
        with pytest.raises(dk.DatabaseCompatibilityError) as error:
            _ = await _read(client=reader, family=family, sample=target)
        assert error.value.record_family == family
        await _check_refusals(path=path, client=reader, family=family)
        assert await asyncio.to_thread(path.read_bytes) == before


@pytest.mark.parametrize(
    "change", ["digest", "tag", "store", "group", "revision", "resource", "legacy"]
)
async def test_audit_artifact_must_match_its_tag_and_metadata(tmp_path: Path, change: str) -> None:
    client = dk.Client(config=dk.ClientConfiguration(base_dir=tmp_path))
    sample = await _author(client=client, name="estimate", version="1.0.0")
    _ = await sample.model.export(
        actor="writer",
        bundle=sample.release,
        store="artifacts",
        path="terms.json",
        idempotency_key="export",
    )
    _ = await client.create_project(actor="other", name="warm")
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
        ("model", "UPDATE dk_model SET kind=?"),
        ("audit", "UPDATE dk_audit SET action=?"),
    ],
)
async def test_invalid_catalog_values_do_not_escape(
    tmp_path: Path, table: str, change: str
) -> None:
    client = dk.Client(config=dk.ClientConfiguration(base_dir=tmp_path))
    project = await client.create_project(name="estimate", actor="writer")
    _ = await project.create_model(
        name="fees", kind=dk.ModelKind.OBSERVED, description="Terms.", actor="writer"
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
        _ = await client.create_project(actor="other", name="forbidden")
    assert before == await asyncio.to_thread(path.read_bytes)


async def test_alignment_lookup_is_bound_to_the_requested_draft(tmp_path: Path) -> None:
    model, source = await create_discovery_workspace(path=tmp_path, gateway=V23Gateway())
    first = await model.discover(actor="editor", sources=(source,))
    second = await model.discover(actor="editor", sources=(source,))
    assert first.reconciliation_id is not None
    assert second.reconciliation_id is not None
    assert first.reconciliation_id != second.reconciliation_id
    config = dk.ClientConfiguration(base_dir=tmp_path)
    client = dk.Client(config=config)
    _ = await client.create_project(actor="writer", name="warm")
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
    for reader in (client, dk.Client(config=config)):
        project = await reader.get_project(name="recruitment")
        target = await project.get_model(name="locators")
        with pytest.raises(dk.DatabaseCompatibilityError) as error:
            _ = await target.get_alignment(alignment_id=first.reconciliation_id)
        assert error.value.record_family == "alignment"
        assert error.value.record_id == first.reconciliation_id.value


async def test_pending_case_listing_checks_identity_within_one_model(tmp_path: Path) -> None:
    config = dk.ClientConfiguration(base_dir=tmp_path)
    client = dk.Client(config=config)
    sample = await _author(client=client, name="estimate", version="1.0.0")
    first, second = [
        await sample.model.propose_definition(
            actor="writer",
            name=name,
            meaning=f"The {name} charge.",
            body=dk.ConceptDefinition(),
            reason="Check the charge.",
        )
        for name in ("estimated", "actual")
    ]
    _ = await client.create_project(actor="writer", name="warm")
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
    for reader in (client, dk.Client(config=config)):
        project = await reader.get_project(name="estimate")
        model = await project.get_model(name="freight")
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await model.list_review_cases()
        with pytest.raises(dk.DatabaseCompatibilityError):
            _ = await model.get_review_case(case_id=first.id)
