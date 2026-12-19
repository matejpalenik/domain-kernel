"""Extract typed proposals with a captured prompt, exact evidence and guarded replay."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager, suppress
from dataclasses import replace
from functools import partial
from time import monotonic
from typing import TYPE_CHECKING, final, override
from uuid import uuid4

from pydantic import TypeAdapter

from domain_kernel.discovery.application.codecs.structured_output import StructuredOutput
from domain_kernel.discovery.application.commands.extract_captured_proposals_command import (
    ExtractCapturedProposalsCommand,
)
from domain_kernel.discovery.application.discovery_intent import DiscoveryIntent
from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.factories.prompts import Prompts
from domain_kernel.discovery.application.policies.coverage import (
    continuation_policy as continuation,
)
from domain_kernel.discovery.application.policies.coverage import (
    omission_windows_policy as omission_windows,
)
from domain_kernel.discovery.application.protocols.batched_proposal_gateway import (
    BatchedProposalGateway,
)
from domain_kernel.discovery.application.protocols.binding_contract_gateway import (
    BindingContractGateway,
)
from domain_kernel.discovery.application.protocols.discovery_stage_limits import (
    DiscoveryStageLimits,
)
from domain_kernel.discovery.application.protocols.extract_proposals import ExtractProposals
from domain_kernel.discovery.application.protocols.profiled_discovery_gateway import (
    ProfiledDiscoveryGateway,
)
from domain_kernel.discovery.application.protocols.schema_discovery_gateway import (
    SchemaDiscoveryGateway,
)
from domain_kernel.discovery.application.requests.bound_proposal_input import (
    BoundProposalInput,
)
from domain_kernel.discovery.application.requests.extraction_request import ExtractionRequest
from domain_kernel.discovery.application.requests.inference_input import InferenceInput
from domain_kernel.discovery.application.requests.model_request import ModelRequest
from domain_kernel.discovery.application.results.model_response import ModelResponse
from domain_kernel.discovery.application.state.leased_extraction import _LeasedExtraction
from domain_kernel.discovery.application.workflows import schema_mapping
from domain_kernel.discovery.application.workflows.compact_discovery import CompactDiscovery
from domain_kernel.discovery.domain.enums.run_status import RunStatus
from domain_kernel.discovery.domain.identifiers.discovery_draft_id import DiscoveryDraftId
from domain_kernel.discovery.domain.identifiers.discovery_run_id import DiscoveryRunId
from domain_kernel.discovery.domain.policies.schema_discovery_policy import SchemaDiscoveryPolicy
from domain_kernel.discovery.domain.snapshots.discovery_draft import DiscoveryDraft
from domain_kernel.discovery.domain.snapshots.extraction_intent import ExtractionIntent
from domain_kernel.discovery.domain.value_objects.discovery_progress import DiscoveryProgress
from domain_kernel.discovery.domain.value_objects.extraction_provenance import ExtractionProvenance
from domain_kernel.reference_packs.application.selection_ports import PackSelectionTransaction
from domain_kernel.shared.application.idempotency.invocation import Invocation
from domain_kernel.shared.application.idempotency.lease_renewal import LeaseRenewal
from domain_kernel.shared.application.idempotency.operation_outcome import OperationOutcome
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.errors.missing_capability_error import MissingCapabilityError
from domain_kernel.shared.errors.resource_limit_error import ResourceLimitError
from domain_kernel.shared.errors.scope_mismatch_error import ScopeMismatchError
from domain_kernel.shared.errors.stale_state_error import StaleStateError
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation
from domain_kernel.shared.validators.sequence_validation import SequenceValidation
from domain_kernel.shared.validators.text_validation import TextValidation
from domain_kernel.sources.domain.errors.evidence_unavailable_error import EvidenceUnavailableError
from domain_kernel.sources.domain.models import SourceRevision
from domain_kernel.sources.domain.parsed import ParsedTable

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Sequence

    from domain_kernel.discovery.application.commands.extract_proposals_command import (
        ExtractProposalsCommand,
    )
    from domain_kernel.discovery.application.protocols.extraction_transaction import (
        ExtractionTransaction,
    )
    from domain_kernel.discovery.application.protocols.read_discovery_evidence import (
        ReadDiscoveryEvidence,
    )
    from domain_kernel.discovery.application.settings.extraction_settings import ExtractionSettings
    from domain_kernel.discovery.domain.value_objects.discovery_coverage import DiscoveryCoverage
    from domain_kernel.discovery.domain.value_objects.interpretation_context import (
        InterpretationContext,
    )
    from domain_kernel.reference_packs.api.packs import ReferencePack
    from domain_kernel.shared.application.protocols.unit_of_work_factory import UnitOfWorkFactory
    from domain_kernel.shared.json_value import JsonValue
    from domain_kernel.sources.domain.models import Evidence


_LEASE_RENEW_INTERVAL = 20
_SCHEMA_FRAME = TypeAdapter(dict[str, object])


@final
class ExtractProposalsService(ExtractProposals):
    """Read exact evidence and persist an immutable draft before returning it."""

    def __init__(
        self,
        *,
        settings: ExtractionSettings,
        evidence: ReadDiscoveryEvidence,
        resources: UnitOfWorkFactory[ExtractionTransaction],
    ) -> None:
        """Bind the original client's gateway and repositories."""
        self._settings = settings
        self._evidence = evidence
        self._resources = resources

    @override
    def for_discovery(self) -> ExtractProposalsService:
        """Apply v23 limits only to the coordinated workflow, not standalone extraction."""
        limits = self._settings
        explicit = limits.explicit_limits
        return ExtractProposalsService(
            settings=replace(
                limits,
                timeout_seconds=limits.timeout_seconds
                if "timeout_seconds" in explicit
                else SchemaDiscoveryPolicy.DISCOVERY_TIMEOUT_SECONDS,
                max_attempts=limits.max_attempts if "max_attempts" in explicit else 1,
                max_proposals=limits.max_proposals
                if "max_proposals" in explicit
                else SchemaDiscoveryPolicy.DISCOVERY_MAX_PROPOSALS,
                max_output_bytes=limits.max_output_bytes
                if "max_output_bytes" in explicit
                else SchemaDiscoveryPolicy.DISCOVERY_MAX_OUTPUT_BYTES,
            ),
            evidence=self._evidence,
            resources=self._resources,
        )

    @override
    def require_discovery(self) -> None:
        """Reject gateways that cannot accept structured discovery requests."""
        gateway = self._settings.gateway
        if not isinstance(gateway, SchemaDiscoveryGateway) or not gateway.supports_schema_discovery:
            raise MissingCapabilityError(
                message="Configure a gateway that supports structured schema discovery."
            )

    @property
    @override
    def workflow_profile(self) -> str | None:
        """The execution profile of the configured staged gateway, when available."""
        gateway = self._settings.gateway
        return gateway.discovery_profile if isinstance(gateway, ProfiledDiscoveryGateway) else None

    @property
    def _proposal_batch_size(self) -> int | None:
        """The per-batch proposal limit for a gateway with batched persistence."""
        gateway = self._settings.gateway
        if isinstance(gateway, BatchedProposalGateway) and gateway.batch_proposals:
            return self._settings.max_proposals

        return None

    @asynccontextmanager
    async def _transaction(self) -> AsyncGenerator[ExtractionTransaction]:
        """Open the exact extraction transaction and always release its resources."""
        async with self._resources() as transaction, transaction.begin():
            yield transaction

    @override
    async def extract(self, *, command: ExtractProposalsCommand) -> DiscoveryDraft:
        """Return a validated result or a stored replay for the same requested extraction."""
        actor = command.actor
        context = command.context
        source_revisions = command.source_revisions
        additional_instructions = command.additional_instructions
        prompt_override = command.prompt_override
        idempotency_key = command.idempotency_key
        on_progress = command.on_progress

        TextValidation.require_text(value=actor, field="Actor")
        revisions = SequenceValidation.snapshot_sequence(
            items=source_revisions,
            item_type=SourceRevision,
            field="Source revisions",
        )
        if not revisions or len(set(revisions)) != len(revisions):
            raise ValueError("Select distinct exact source revisions")

        if any(item.project_id != context.scope.project_id for item in revisions):
            raise ScopeMismatchError

        schema = StructuredOutput.response_schema()
        prompt = Prompts.capture_prompt(
            additional_instructions=additional_instructions,
            prompt_override=prompt_override,
            schema_json=schema,
        )

        return await self.extract_captured(
            command=ExtractCapturedProposalsCommand(
                actor=actor,
                idempotency_key=idempotency_key,
                request=ExtractionRequest(
                    context=context,
                    revisions=revisions,
                    prompt=prompt,
                    schema=schema,
                    callback=on_progress,
                ),
            ),
        )

    @override
    async def extract_captured(self, *, command: ExtractCapturedProposalsCommand) -> DiscoveryDraft:
        """Recover or execute a request with its original schema, prompt and context."""
        actor = command.actor
        idempotency_key = command.idempotency_key
        request = command.request

        context = request.context
        invocation = Invocation.resolve(
            project_id=context.scope.project_id,
            model_id=context.scope.model_id,
            operation="extract_proposals",
            actor=actor,
            key=idempotency_key,
            intent=DiscoveryIntent.extraction(
                revisions=request.revisions,
                prompt=request.prompt,
                schema_version=request.schema_version,
                sources=tuple(item.id for item in request.schema_sources)
                if request.schema_sources is not None
                else None,
            ),
        )

        async with self._transaction() as transaction:
            lease = await transaction.operations.claim(invocation=invocation, owner=uuid4().hex)
            if isinstance(lease, OperationOutcome):
                if lease.resource_kind != "discovery_draft":
                    raise StaleStateError(message="Inspect the stored extraction outcome.")

                restored = await transaction.extraction.draft(
                    identifier=DiscoveryDraftId(value=lease.resource_id),
                    scope=context.scope,
                )
                if (
                    tuple(restored.source_revisions) != request.revisions
                    or restored.prompt.additional_instructions
                    != request.prompt.additional_instructions
                    or restored.prompt.prompt_override != request.prompt.prompt_override
                ):
                    raise StaleStateError(
                        message="The extraction differs from the original request."
                    )
                return restored

        leased = _LeasedExtraction(invocation=invocation, lease=lease)

        try:
            draft = await self._with_lease(request=request, leased=leased)

            async with self._transaction() as transaction:
                batch_size = (
                    self._proposal_batch_size
                    if not (draft.relationship_bindings or draft.schema_mappings)
                    else None
                )
                if batch_size is None:
                    await transaction.extraction.complete(draft=draft)
                else:
                    await transaction.extraction.complete(draft=draft, batch_size=batch_size)

                await transaction.operations.complete(
                    invocation=invocation,
                    lease=leased.lease,
                    outcome=OperationOutcome(
                        resource_kind="discovery_draft",
                        resource_id=draft.id.value,
                        # Per-source checkpoints have their own run and source binding.
                        resource_version=Hashing.hash_bytes(
                            content=RecordCodec.encode(value=draft)
                        ).value
                        if request.run_id is None or request.schema_sources is not None
                        else None,
                    ),
                )
        except BaseException:
            with suppress(StaleStateError):
                async with self._transaction() as transaction:
                    await transaction.operations.release(invocation=invocation, lease=leased.lease)

            raise

        if request.callback is not None:
            request.callback(
                DiscoveryProgress(
                    scope=context.scope,
                    run_id=draft.run_id,
                    stage=RunStatus.NEEDS_REVIEW,
                    completed=len(request.revisions),
                    total=len(request.revisions),
                )
            )

        return draft

    async def _with_lease(
        self,
        *,
        request: ExtractionRequest,
        leased: _LeasedExtraction,
    ) -> DiscoveryDraft:
        """Renew the exact extraction lease while captured provider work runs."""

        async def renew() -> None:
            """Renew the current lease in a short transaction before it expires."""
            async with self._transaction() as transaction:
                updated = await transaction.operations.renew(
                    invocation=leased.invocation, lease=leased.lease
                )

            leased.lease = updated

        return await LeaseRenewal.run(
            work=self._execute(request=request), renew=renew, interval=_LEASE_RENEW_INTERVAL
        )

    async def _inputs(
        self, *, revisions: Sequence[SourceRevision], parent: DiscoveryDraft | None = None
    ) -> tuple[InferenceInput, ...]:
        """Read captured evidence within the configured input byte budget."""
        inputs: list[InferenceInput] = []
        remaining = self._settings.max_input_bytes
        for revision in revisions:
            start = len(inputs)
            pinned = (
                tuple(
                    dict.fromkeys(
                        window.evidence
                        for manifest in parent.coverage
                        if manifest.source == revision
                        for window in manifest.windows
                    )
                )
                if parent is not None
                else None
            )
            async for evidence in self._evidence(revision=revision, pinned=pinned):
                remaining -= len(evidence.excerpt.encode())
                if remaining < 0:
                    raise ResourceLimitError(
                        message="Select a corpus within the inference input budget."
                    )

                inputs.append(
                    InferenceInput(
                        text=evidence.excerpt,
                        evidence=(evidence.evidence,),
                        is_table=isinstance(evidence.part, ParsedTable),
                    )
                )

            if start == len(inputs):
                raise EvidenceUnavailableError

        return tuple(inputs)

    async def _execute(self, *, request: ExtractionRequest) -> DiscoveryDraft:
        """Reserve and extract the captured source frame into a validated draft."""
        context = request.context
        inputs = await self._inputs(
            revisions=request.revisions, parent=request.ancestry[0] if request.ancestry else None
        )
        corpus = tuple(citation for item in inputs for citation in item.evidence)
        fingerprint = DiscoveryIntent.fingerprint(request=request, corpus=corpus)
        intent = ExtractionIntent(
            id=DiscoveryDraftId(value=uuid4().hex),
            run_id=request.run_id or DiscoveryRunId(value=uuid4().hex),
            context=context,
            source_revisions=request.revisions,
            prompt=request.prompt,
            processing_fingerprint=fingerprint,
        )

        async with self._transaction() as transaction:
            await transaction.extraction.reserve(intent=intent)

        if request.schema_version == SchemaDiscoveryPolicy.SCHEMA_V23:
            return await self._discover_schema(request=request, intent=intent, inputs=inputs)

        return await self._capture_observations(
            request=request, intent=intent, inputs=inputs, corpus=corpus
        )

    async def _discover_schema(
        self,
        *,
        request: ExtractionRequest,
        intent: ExtractionIntent,
        inputs: tuple[InferenceInput, ...],
    ) -> DiscoveryDraft:
        """Draft and review the whole question set using its exact source inputs."""
        self.require_discovery()
        draft = DiscoveryDraft(
            id=intent.id,
            scope=intent.context.scope,
            run_id=intent.run_id,
            context=intent.context,
            source_revisions=intent.source_revisions,
            proposals=(),
            prompt=intent.prompt,
            processing_fingerprint=intent.processing_fingerprint,
            provenance=ExtractionProvenance(
                processing_fingerprint=intent.processing_fingerprint,
                extractor_id="domain-kernel/schema-discovery",
                extractor_version=SchemaDiscoveryPolicy.SCHEMA_V23,
            ),
        )
        if request.schema_sources is None:
            return draft

        gateway = self._settings.gateway
        attempts = SchemaDiscoveryPolicy.DISCOVERY_STAGE_ATTEMPTS
        if isinstance(gateway, DiscoveryStageLimits):
            attempts = min(attempts, gateway.discovery_stage_attempts)

        if "max_attempts" in self._settings.explicit_limits:
            attempts = min(attempts, self._settings.max_attempts)

        call = partial(
            self._schema_call,
            deadline=monotonic() + self._settings.timeout_seconds,
            attempts=attempts,
        )
        modeled = await CompactDiscovery(
            call=call,
            maximum=self._settings.max_proposals,
            max_input_bytes=self._settings.max_input_bytes,
            attempts=attempts,
        ).discover(intent=intent, draft=draft, inputs=inputs, previous=request.schema_prior)
        pack = await self._schema_reference_pack(context=intent.context)
        if pack is None or not modeled.proposals:
            return modeled

        prior_receipt = _SCHEMA_FRAME.validate_json(
            (request.schema_prior.schema_review_receipt if request.schema_prior else None) or "{}"
        )
        receipt = _SCHEMA_FRAME.validate_json(modeled.schema_review_receipt or "{}")
        cycle = receipt.get("repair_cycle") if prior_receipt.get("mapping_pending") else None

        try:
            compared = await schema_mapping.SchemaMapping.compare(
                draft=modeled,
                pack=pack,
                intent=intent,
                call=call,
                retry_cycle=cycle if isinstance(cycle, int) else None,
            )
        except (InferenceError, ResourceLimitError):
            return replace(
                modeled, schema_review_receipt=json.dumps({**receipt, "mapping_pending": True})
            )

        if (
            compared.proposals != modeled.proposals
            or compared.schema_questions != modeled.schema_questions
            or compared.schema_observations != modeled.schema_observations
        ):
            raise InferenceError(message="Reference comparison changed the frozen local draft.")

        return compared

    async def _capture_observations(
        self,
        *,
        request: ExtractionRequest,
        intent: ExtractionIntent,
        inputs: tuple[InferenceInput, ...],
        corpus: tuple[Evidence, ...],
    ) -> DiscoveryDraft:
        """Decode and retain the source-backed bindings and proposals."""
        context = request.context
        fingerprint = intent.processing_fingerprint
        approved: tuple[JsonValue, ...] = tuple(
            {"name": item.name, "meaning": item.meaning, "kind": item.kind.value}
            for item in context.approved_definitions
        )
        context_json = CanonicalJson.encode(
            value={"description": context.model_description, "approved_meanings": approved},
        ).decode()
        policy = self._settings
        if (
            len(context_json.encode()) + sum(len(item.text.encode()) for item in inputs)
            > policy.max_input_bytes
        ):
            raise ResourceLimitError(
                message="Keep the interpretation context and corpus within the input budget."
            )

        if request.callback is not None:
            request.callback(
                DiscoveryProgress(
                    scope=context.scope,
                    run_id=intent.run_id,
                    stage=RunStatus.EXTRACTING,
                    completed=0,
                    total=len(request.revisions),
                )
            )

        response = await self._generate(
            request=ModelRequest(
                instructions=request.prompt.effective_instructions,
                inputs=inputs,
                response_schema_json=request.schema,
                request_id=intent.run_id.value,
                timeout_seconds=policy.timeout_seconds,
                context_json=context_json,
                discovery_output_bytes=policy.max_output_bytes,
                discovery_continuation=continuation.ContinuationPolicy.select_windows(
                    previous=request.ancestry[0], inputs=inputs
                )
                if request.ancestry
                else (),
                discovery_pending_concepts=continuation.ContinuationPolicy.pending_concepts(
                    ancestry=request.ancestry, context=context
                ),
                scope=context.scope,
                approved_concept_pins=tuple(
                    (item.name, item.id.value, item.revision)
                    for item in context.approved_definitions
                    if item.kind.value == "concept"
                ),
                approved_concept_aliases=tuple(
                    (item.name, tuple(item.aliases))
                    for item in context.approved_definitions
                    if item.kind.value == "concept" and item.aliases
                ),
            ),
        )
        if (
            len(response.output_json.encode())
            + len((response.discovery_binding_json or "").encode())
            > policy.max_output_bytes
        ):
            raise InferenceError(
                message="Keep the provider output within the configured byte budget."
            )

        provenance = ExtractionProvenance(
            processing_fingerprint=fingerprint,
            extractor_id="domain-kernel/structured-extractor",
            extractor_version=request.prompt.response_schema_version,
            provider_model_id=response.model_id,
            provider_endpoint=response.provider_endpoint,
            provider_request_id=response.provider_request_id,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
        )
        bindings = ()
        if response.discovery_binding_json is None:
            gateway = self._settings.gateway
            if self.workflow_profile is not None and (
                not isinstance(gateway, BindingContractGateway) or gateway.binding_contract
            ):
                raise InferenceError(
                    message="The staged response is missing its endpoint bindings."
                )

            proposals = StructuredOutput.decode_proposals(
                output=response.output_json,
                context=context,
                corpus=corpus,
                provenance=provenance,
                max_proposals=policy.max_proposals if self._proposal_batch_size is None else None,
            )
        else:
            proposals, bindings = StructuredOutput.decode_bound_proposals(
                output=response.output_json,
                binding_json=response.discovery_binding_json,
                request=BoundProposalInput(
                    context=context,
                    inputs=inputs,
                    provenance=provenance,
                    run_id=intent.run_id,
                    max_proposals=policy.max_proposals,
                ),
            )

        coverage = self._decode_coverage(response=response, inputs=inputs)
        held, provisional = (
            StructuredOutput.decode_held_relationships(
                content=response.discovery_held_json, inputs=inputs, proposals=proposals
            )
            if response.discovery_held_json is not None
            else ((), {})
        )
        if request.ancestry:
            if not coverage:
                raise InferenceError(message="Use coverage receipts for a continuation draft.")

            coverage = continuation.ContinuationPolicy.merge_coverage(
                completed=coverage, previous=request.ancestry[0]
            )
            proposals, deferred = continuation.ContinuationPolicy.delta(
                proposals=proposals,
                ancestry=request.ancestry,
                context=context,
                provisional_holds=provisional,
            )
            held += deferred
        elif provisional:
            raise InferenceError(
                message="Check provisional dependencies in a linked discovery run."
            )

        return DiscoveryDraft(
            id=intent.id,
            scope=context.scope,
            run_id=intent.run_id,
            context=context,
            source_revisions=request.revisions,
            proposals=proposals,
            prompt=request.prompt,
            processing_fingerprint=fingerprint,
            provenance=provenance,
            relationship_bindings=bindings,
            coverage=coverage,
            held_relationships=held,
        )

    async def _schema_reference_pack(
        self,
        *,
        context: InterpretationContext,
    ) -> ReferencePack | None:
        """Read the exact reference pack pinned in the interpretation context."""
        if context.reference_pack is None:
            return None

        async with self._transaction() as transaction:
            if not isinstance(transaction, PackSelectionTransaction):
                raise MissingCapabilityError(
                    message="Resolve the captured reference pack for discovery."
                )

            pack = await transaction.packs.get(scope=context.scope)
            if pack is None or pack.pin != context.reference_pack:
                raise StaleStateError(message="The captured discovery reference pack has changed.")

        return pack

    async def _schema_call(  # noqa: PLR0913 - The request frame is part of replay identity.
        self,
        *,
        intent: ExtractionIntent,
        stage: str,
        instructions: str,
        schema: str,
        inputs: tuple[InferenceInput, ...],
        context_json: str,
        deadline: float,
        attempts: int,
    ) -> ModelResponse:
        """Dispatch a stage using its captured prompt, schema, and replay identity."""
        policy = self._settings
        input_bytes = sum(len(item.text.encode()) for item in inputs)
        # Compact drafting has its own validation retries; each review pass gets one call.
        maximum = 1 if stage in SchemaDiscoveryPolicy.COMPACT_STAGES else attempts
        for attempt in range(maximum):
            frame = (
                context_json
                if attempt == 0
                else json.dumps(
                    {**_SCHEMA_FRAME.validate_json(context_json), "attempt": attempt + 1},
                    ensure_ascii=False,
                )
            )
            if len(frame.encode()) + input_bytes > policy.max_input_bytes:
                raise ResourceLimitError(
                    message="Keep the schema evidence and context within the input budget."
                )

            remaining = deadline - monotonic()
            if remaining <= 0:
                raise InferenceError(message="The discovery inference budget expired.")

            request = ModelRequest(
                request_id=f"{intent.run_id.value}/{intent.processing_fingerprint}/{stage}",
                inputs=inputs,
                context_json=frame,
                instructions=instructions,
                response_schema_json=schema,
                provider_stage=stage,
                scope=intent.context.scope,
                timeout_seconds=min(
                    remaining, SchemaDiscoveryPolicy.DISCOVERY_STAGE_TIMEOUT_SECONDS
                ),
                discovery_output_bytes=policy.max_output_bytes,
            )

            try:
                response = await self._attempt(request=request)
            except InferenceError as error:
                if not error.retryable or attempt + 1 == maximum:
                    raise
            else:
                break
        else:
            raise AssertionError("Configure at least one discovery attempt.")

        if len(response.output_json.encode()) > policy.max_output_bytes:
            raise InferenceError(
                message="Keep the schema response within the configured output budget."
            )

        return response

    def _decode_coverage(
        self, *, response: ModelResponse, inputs: tuple[InferenceInput, ...]
    ) -> tuple[DiscoveryCoverage, ...]:
        """Validate the provider's recorded omission coverage against the captured revisions."""
        return (
            omission_windows.OmissionWindowsPolicy.decode(
                content=response.discovery_coverage_json, inputs=inputs
            )
            if response.discovery_coverage_json is not None
            else ()
        )

    async def _generate(self, *, request: ModelRequest) -> ModelResponse:
        """Dispatch the exact captured request and honor the configured attempt limits."""
        attempts = self._settings.max_attempts
        for step in range(attempts):
            try:
                return await self._attempt(request=request)
            except InferenceError as error:
                if not error.retryable or step + 1 == attempts:
                    raise

        raise AssertionError("Inference policy must allow at least one attempt")

    async def _attempt(self, *, request: ModelRequest) -> ModelResponse:
        """Call the gateway with the captured request timeout and validate its response."""
        try:
            async with asyncio.timeout(delay=request.timeout_seconds):
                response = await self._settings.gateway.generate(request=request)

            RuntimeTypeValidation.require_exact(
                value=response, expected=ModelResponse, field="Provider response"
            )
        except TimeoutError:
            raise InferenceError(
                message="The inference provider timed out.", retryable=True
            ) from None
        except OSError:
            raise InferenceError(
                message="Check access to the inference provider.", retryable=True
            ) from None
        except (TypeError, ValueError, RuntimeError):
            raise InferenceError(
                message="Check the inference provider configuration and response."
            ) from None

        return response
