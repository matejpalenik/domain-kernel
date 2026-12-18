"""Check the stream across actual SQLite and PostgreSQL resource scopes."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import pytest

from domain_kernel import CaseStatus, DomainModelBuilder, ModelKind
from tests.support.persistence.client import client_with_transactions

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from domain_kernel import ReviewCase
    from domain_kernel.shared.application.protocols.catalog_transaction import CatalogTransaction
    from tests.support.persistence.database_backend import DatabaseBackend


@pytest.mark.integration
@pytest.mark.asyncio
async def test_review_stream_owns_no_resources_while_suspended(
    database_backend: DatabaseBackend,
) -> None:
    backend = database_backend.factory()
    opened = active = 0
    entered = asyncio.Event()
    block = False

    @asynccontextmanager
    async def transactions() -> AsyncGenerator[CatalogTransaction]:
        nonlocal opened, active
        async with backend() as transaction:
            active += 1
            opened += 1
            try:
                if block:
                    entered.set()
                    await asyncio.Future[None]()
                yield transaction
            finally:
                active -= 1

    client = client_with_transactions(config=database_backend.config, transactions=transactions)
    project = await client.create_project(actor="author", name="catalog")
    model = await project.create_model(
        actor="author", name="observed", kind=ModelKind.OBSERVED, description="Inspect cases."
    )
    builder = DomainModelBuilder(model_info=model.info)
    _ = builder.add_concept(name="receipt", meaning="Evidence of delivery.")
    _ = await model.propose_change_plan(
        actor="author", plan=builder.build_change_plan(reason="Inspect.")
    )
    page = await model.list_review_cases(status=CaseStatus.PENDING, limit=1)
    count = opened
    stream = model.iter_review_cases(status=CaseStatus.PENDING, page_size=1)
    assert opened == count
    async for item in stream:
        assert active == 0
        assert item == page.items[0]
        break
    assert opened == count + 1
    assert active == 0

    async def advance() -> ReviewCase:
        return await anext(model.iter_review_cases(page_size=1))

    block = True
    async with asyncio.timeout(10):
        task = asyncio.create_task(advance())
        _ = await entered.wait()
        _ = task.cancel()
        with pytest.raises(asyncio.CancelledError):
            _ = await task
    assert active == 0
    block = False
    assert await advance() == page.items[0]
