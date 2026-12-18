"""Construct one real installed reader without making authorization a public SDK factory."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import domain_kernel as dk
from domain_kernel._composition import source_runtime, transaction_resources
from domain_kernel._settings import load_settings
from domain_kernel.discovery.api.proposal_invocation import ProposalInvocation
from domain_kernel.discovery.application.services.proposal_service import ProposalService
from domain_kernel.discovery.application.services.read_evidence_service import ReadEvidenceService
from domain_kernel.discovery.application.state.evidence_lease import EvidenceLease
from domain_kernel.discovery.application.value_objects.capture_selection import CaptureSelection
from domain_kernel.discovery.domain.value_objects.evidence_context import EvidenceContext
from domain_kernel.discovery.domain.value_objects.proposal_scope import ProposalScope
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.application.idempotency.lease import Lease
from domain_kernel.shared.hashing import Hashing
from domain_kernel.sources.application.service import Sources

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator


@asynccontextmanager
async def _open(*, name: str, text: str, limit: int) -> AsyncGenerator[ReadEvidenceService]:
    """Supply a real file-backed SDK capture with no provider or optional dependencies."""
    config = dk.ClientConfiguration(base_dir=Path.cwd())
    settings = load_settings(config=config)
    resources = transaction_resources(settings=settings)
    project = await dk.Client(config=config).create_project(actor="owner", name=name)
    capture = await project.ingest_source(
        actor="owner",
        name="rule",
        source=dk.Statement(
            text=text,
            speaker=dk.Person(id=dk.PersonId("owner"), name="Owner", role="owner"),
            context="Evidence fixture",
            form=dk.StatementForm.QUOTATION,
            intent=dk.StatementIntent.ASSERTION,
        ),
    )
    scope = dk.ModelScope(project_id=project.id, model_id=dk.ModelId("fixture"))
    operation = Invocation.resolve(
        project_id=scope.project_id,
        model_id=scope.model_id,
        operation="advance_discovery",
        key="run",
        actor="owner",
        intent="run",
    )
    async with resources() as tx, tx.begin():
        lease = await tx.operations.claim(invocation=operation, owner="fixture")
    if not isinstance(lease, Lease):
        raise TypeError("Expected a fresh controlled invocation.")
    authority = EvidenceLease(resources=resources, operation=operation, lease=lease)
    try:
        async with ReadEvidenceService.open_evidence(
            lease=authority,
            sources=Sources(
                project_id=project.id,
                resources=resources,
                runtime=source_runtime(settings=settings, integrations=dk.ClientIntegrations()),
            ),
            selections=(CaptureSelection(inspected=capture, role="policy"),),
            limits=dk.EvidenceReadLimits(
                max_page_bytes=limit,
                max_total_bytes=limit,
                max_page_reads=1,
                max_issued_witnesses=1,
                max_distinct_captures=1,
                max_elapsed_seconds=30.0,
                max_concurrent_reads=1,
            ),
            context=EvidenceContext(
                scope=scope,
                run_id=dk.DiscoveryRunId("run"),
                intent=operation.request_hash,
                strategy=Hashing.hash_bytes(content=b"fixture"),
                approved=Hashing.hash_bytes(content=b"empty"),
                pins=Hashing.hash_bytes(content=b"no pins"),
            ),
        ) as service:
            yield service
    finally:
        async with resources() as tx, tx.begin():
            await tx.operations.release(invocation=operation, lease=authority.current)


@asynccontextmanager
async def open_fixture() -> AsyncGenerator[tuple[dk.EvidenceReader, dk.EvidenceManifest]]:
    """Provide the original reader journey with a fresh project."""
    async with _open(name="rules", text="Suppliers notify buyers.", limit=256) as service:
        yield dk.EvidenceReader(service=service), service.manifest


@asynccontextmanager
async def open_strategy() -> AsyncGenerator[tuple[dk.DiscoveryInput, dk.ProposalValidator]]:
    """Approve an independent scope for a synthetic domestic purchasing policy."""
    text = (
        "Domestic purchases only. Each purchase order has a unique order number and one "
        "supplier. A supplier may have any number of orders. Manually check the register "
        "and review missing suppliers. Two suppliers use S1."
    )
    async with _open(name="orders", text=text, limit=512) as service:
        scope = ProposalScope(
            manifest=service.manifest,
            purpose="Procurement",
            questions=(dk.CompetencyQuestion(id="q", text="How do we identify suppliers?"),),
            context=dk.DiscoveryContext(),
            limits=dk.ProposalLimits(),
            descriptor=dk.PipelineDescriptor(
                name="procurement",
                version="1",
                kinds=(
                    dk.DefinitionKind.CONCEPT,
                    dk.DefinitionKind.RELATIONSHIP,
                    dk.DefinitionKind.RULE,
                    dk.DefinitionKind.ACCEPTANCE_CHECK,
                ),
            ),
        )
        owner = ProposalService(scope=scope, reader=service)
        yield ProposalInvocation.request(owner=owner), dk.ProposalValidator(service=owner)
