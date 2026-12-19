"""Benign independent source recipes and controlled SDK invocation fixtures."""

from __future__ import annotations

from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager, suppress
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

import domain_kernel as dk
from domain_kernel._composition import source_runtime
from domain_kernel._settings import load_settings
from domain_kernel.configuration import Retention
from domain_kernel.discovery.application.services.read_evidence_service import ReadEvidenceService
from domain_kernel.discovery.application.state.evidence_lease import EvidenceLease
from domain_kernel.discovery.domain.value_objects.evidence_context import EvidenceContext
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.application.idempotency.lease import Lease
from domain_kernel.shared.application.idempotency.lease_renewal import LeaseRenewal
from domain_kernel.shared.hashing import Hashing
from domain_kernel.sources.application.service import Sources
from domain_kernel.sources.domain.models import RetainedExcerpt

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from domain_kernel.discovery.application.value_objects.capture_selection import CaptureSelection
    from domain_kernel.sources.application.service import SourceRuntime
    from tests.support.persistence.database_backend import DatabaseBackend

LIMITS = dk.EvidenceReadLimits(
    max_page_bytes=32768,
    max_total_bytes=5 * 1024 * 1024,
    max_page_reads=512,
    max_distinct_captures=64,
    max_issued_witnesses=1024,
    max_elapsed_seconds=120.0,
    max_concurrent_reads=2,
)


def text_entry(*, text: str, position: int) -> RetainedExcerpt:
    """Supply one test citation without opening a workspace."""
    origin = dk.ParsedSourceOrigin(
        provider="test",
        document_id="article",
        document_revision="1",
        captured_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    revision = dk.SourceRevision(
        project_id=dk.ProjectId("p"),
        source_id=dk.SourceId("s"),
        revision_id=dk.SourceRevisionId("sha256:" + "0" * 64),
        byte_length=32,
        origin=origin,
    )
    locator = dk.ExternalLocation(key=str(position))
    return RetainedExcerpt(
        evidence=dk.Evidence(
            id=dk.EvidenceId(str(position)),
            source=revision,
            locator=locator,
            processing=dk.ProcessingRecord(
                source=revision, fingerprint="p", parser_id="test", parser_version="1"
            ),
        ),
        part=dk.ParsedText(text=text, locator=locator),
    )


async def ingest(
    *, project: dk.Project, name: str, parts: tuple[dk.ParsedPart, ...]
) -> dk.IngestedSource:
    """Capture only the caller's fixture values through the public host API."""
    return await project.ingest_source(
        actor="owner",
        name=name,
        source=dk.ParsedSource(
            origin=dk.ParsedSourceOrigin(
                provider="test",
                document_id=name,
                document_revision="1",
                captured_at=datetime(2026, 1, 1, tzinfo=UTC),
            ),
            parts=parts,
        ),
    )


def prose(*texts: str) -> tuple[dk.ParsedText, ...]:
    """Supply stable locators that remain distinct for repeated text."""
    return tuple(
        dk.ParsedText(text=t, locator=dk.ExternalLocation(key=f"p-{i:04d}"))
        for i, t in enumerate(texts)
    )


class OfflineResolver:
    """Fail if a supposedly retained host capture contacts a provider."""

    def open(
        self, *, origin: dk.ParsedSourceOrigin, limits: dk.ProcessingLimits
    ) -> AbstractAsyncContextManager[dk.ParsedPayload]:
        """Reject unexpected upstream resolution."""
        message = f"Unexpected access to {origin.provider} with {limits.max_source_bytes} bytes."
        raise AssertionError(message)


def client(*, backend: DatabaseBackend) -> dk.Client:
    """Keep local fixture payloads under the SDK's explicit normalized retention policy."""
    return dk.Client(
        config=backend.config.model_copy(update={"retention": Retention(extracted_text=True)}),
        integrations=dk.ClientIntegrations(
            parsed_source_providers=[
                dk.ParsedSourceProvider(name="test", resolver=OfflineResolver())
            ]
        ),
    )


@asynccontextmanager
async def reading(
    *,
    backend: DatabaseBackend,
    selections: tuple[CaptureSelection, ...],
    limits: dk.EvidenceReadLimits = LIMITS,
    integrations: dk.ClientIntegrations | None = None,
    config: dk.ClientConfiguration | None = None,
) -> AsyncGenerator[ReadEvidenceService]:
    """Acquire one real discovery lease and always release its latest snapshot."""
    run = "run"
    project_id = selections[0].inspected.revision.project_id
    factory = backend.factory()
    operation = Invocation.resolve(
        project_id=project_id,
        model_id=dk.ModelId("model"),
        operation="advance_discovery",
        key=run,
        actor="owner",
        intent=run,
    )
    async with factory() as tx, tx.begin():
        lease = await tx.operations.claim(invocation=operation, owner=uuid4().hex)
    assert isinstance(lease, Lease)
    authority = EvidenceLease(resources=factory, operation=operation, lease=lease)
    try:
        async with leased_reading(
            backend=backend,
            authority=authority,
            selections=selections,
            limits=limits,
            runtime=source_runtime(
                settings=load_settings(config=config or backend.config),
                integrations=integrations or dk.ClientIntegrations(),
            ),
        ) as reader:
            yield reader
    finally:
        with suppress(dk.StaleStateError):
            async with factory() as tx, tx.begin():
                await tx.operations.release(invocation=operation, lease=authority.current)


@asynccontextmanager
async def leased_reading(
    *,
    backend: DatabaseBackend,
    authority: EvidenceLease,
    selections: tuple[CaptureSelection, ...],
    limits: dk.EvidenceReadLimits = LIMITS,
    runtime: SourceRuntime,
) -> AsyncGenerator[ReadEvidenceService]:
    """Exercise the reader when stored data changes after the owner acquired its lease."""
    operation = authority.operation
    project_id = operation.project_id
    run = operation.idempotency_key
    sources = Sources(project_id=project_id, resources=backend.factory(), runtime=runtime)
    invocation = ReadEvidenceService.open_evidence(
        lease=authority,
        sources=sources,
        selections=selections,
        limits=limits,
        context=EvidenceContext(
            scope=dk.ModelScope(project_id=project_id, model_id=dk.ModelId("model")),
            run_id=dk.DiscoveryRunId(run),
            intent=operation.request_hash,
            strategy=Hashing.hash_bytes(content=b"controlled"),
            approved=Hashing.hash_bytes(content=b"context"),
            pins=Hashing.hash_bytes(content=b"pins"),
        ),
    )
    async with AsyncExitStack() as stack:
        # The owner remains responsible for its heartbeat even while pinning a large scope.
        yield await LeaseRenewal.run(
            work=stack.enter_async_context(invocation), renew=authority.renew, interval=10.0
        )
