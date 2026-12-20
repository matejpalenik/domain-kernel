"""A provider-free producer installed with the core package in an empty directory."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import assert_type

import domain_kernel as dk

_AUTHOR = "warehouse:author"


async def projects() -> dk.Project:
    """Check lazy construction, names, nominal identities and opaque cursors."""
    before = set(Path.cwd().iterdir())
    client = dk.Client(actor=_AUTHOR)
    if set(Path.cwd().iterdir()) != before:
        raise RuntimeError("Client construction changed the workspace")
    project = await client.create_project(name="receiving")
    _ = await client.create_project(name="shipping")
    first = await client.list_projects(limit=1)
    _ = assert_type(first, dk.Page[dk.ProjectInfo])
    _ = assert_type(project.id, dk.ProjectId)
    if first.next_cursor is None:
        raise RuntimeError("Missing second project")
    second = await client.list_projects(limit=1, cursor=first.next_cursor)
    if {item.name for item in first.items + second.items} != {"receiving", "shipping"}:
        raise RuntimeError("Project pagination lost a project")
    return project


async def statement(*, project: dk.Project) -> dk.SourceRevision:
    """Ingest and retrieve a typed source without starting discovery."""
    header_row = 2
    if dk.CSV(path="receipts.csv", header_row=header_row).header_row != header_row:
        raise RuntimeError("CSV ignored the requested header row")
    result = await project.ingest_source(
        name="policy",
        source=dk.Statement(
            text="A receipt records a delivery.",
            speaker=dk.Person(id=dk.PersonId(value="owner"), name="Owner", role="Manager"),
            context="Incoming goods",
            form=dk.StatementForm.QUOTATION,
            intent=dk.StatementIntent.ASSERTION,
        ),
    )
    _ = assert_type(result.revision, dk.SourceRevision)
    if await project.get_source(name="policy") != await project.get_source(
        source_id=result.revision.source_id
    ):
        raise RuntimeError("Source lookups disagree")
    return result.revision


async def discovery(*, model: dk.Model, revision: dk.SourceRevision) -> None:
    """An unconfigured client must refuse discovery without starting provider work."""
    try:
        _ = await model.discover(sources=(revision,))
    except dk.MissingCapabilityError as error:
        if error.code != "missing_capability" or "gateway" not in str(error):
            raise RuntimeError("Discovery needs an actionable diagnostic") from error
    else:
        raise RuntimeError("Discovery ran without an explicit gateway")


async def author(*, model: dk.Model) -> dk.ReviewCase:
    """Author connected definitions locally and submit once."""
    builder = dk.DomainModelBuilder(
        model_info=model.info,
        authorship=dk.AuthoredOrigin(
            actor=_AUTHOR,
            at=datetime.now(UTC),
            reason="Author the receiving vocabulary.",
            intent=True,
        ),
    )
    receipt = builder.add_concept(name="receipt", meaning="A delivery record.")
    delivery = builder.add_concept(name="delivery", meaning="A consignment of goods.")
    _ = assert_type(receipt, dk.DefinitionId)
    single = dk.RelationshipCardinality.one_to_one()
    bounds = dk.CardinalityBounds(minimum=dk.Count(value=0), maximum=dk.Count(value=1))
    if single.incoming != bounds or single.outgoing != bounds:
        raise RuntimeError("One-to-one participation must allow zero or one relationship")
    _ = builder.add_relationship(
        name="records",
        meaning="A receipt records a delivery.",
        source=receipt,
        target=delivery,
        cardinality=dk.RelationshipCardinality.many_to_many(),
    )
    plan = builder.build_change_plan(reason="Review the receiving vocabulary.")
    return await model.propose_change_plan(plan=plan)


async def review(*, model: dk.Model, case: dk.ReviewCase) -> None:
    """Compare lazy and paged inspection, then record the inspected change."""
    page = await model.list_review_cases()
    _ = assert_type(page, dk.Page[dk.ReviewCase])
    streamed = [item async for item in model.iter_review_cases(page_size=1)]
    if tuple(streamed) != page.items or case not in page.items or len(page.items) <= 1:
        raise RuntimeError("Expected the same inspected case")
    decision = dk.AcceptChanges(reason="Checked the definition and relationship.")
    impact = await model.preview_decision(case=case, decision=decision)
    if not impact.definition_changes or (await model.list_review_cases()).items != page.items:
        raise RuntimeError("Preview changed the workspace or had no effect")
    receipt = await model.record_decision(case=case, decision=decision)
    if receipt.case_id != case.id:
        raise RuntimeError("Unexpected review receipt")
    concept = await model.get_concept(name="receipt")
    _ = assert_type(concept, dk.Concept)
    if (await model.get_definition(definition_id=concept.id)).name != "receipt":
        raise RuntimeError("Definition lookup lost the concept")
    try:
        _ = await model.get_definition(name="absent")
    except dk.DefinitionNotFoundError as error:
        if error.code != "definition_not_found" or error.retryable:
            raise RuntimeError("Missing definitions need an actionable diagnostic") from error
    else:
        raise RuntimeError("A missing name must raise DefinitionNotFoundError")


async def publish(*, model: dk.Model) -> bytes:
    """Publish the inspected version and read it again through a fresh client."""
    prepared = await model.prepare_publication()
    bundle = await model.publish(
        publication=prepared,
        version="1.0.0",
        reason="Approved for transfer.",
    )
    _ = assert_type(bundle, dk.DomainModelBundle)
    project = await dk.Client(actor="warehouse:publisher").get_project(name="receiving")
    restored = await project.get_model(name="current")
    if (
        restored.info.scope != model.info.scope
        or await restored.get_version(version=bundle.version) != bundle
    ):
        raise RuntimeError("Reopened release differs")
    return bundle.serialize()


async def main() -> bytes:
    """Exercise all ordinary producer operations on a local workspace."""
    project = await projects()
    revision = await statement(project=project)
    model = await project.create_model(
        name="current", kind=dk.ModelKind.OBSERVED, description="Current practice."
    )
    _ = await project.create_model(
        name="future", kind=dk.ModelKind.PROPOSED, description="Future practice."
    )
    await discovery(model=model, revision=revision)
    await review(model=model, case=await author(model=model))
    return await publish(model=model)


if __name__ == "__main__":
    _ = Path("release.json").write_bytes(asyncio.run(main()))
