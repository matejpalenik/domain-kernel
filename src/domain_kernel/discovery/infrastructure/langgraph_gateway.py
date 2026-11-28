"""Optional staged document discovery. Approved model state belongs to the SDK."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from importlib import import_module
from typing import TYPE_CHECKING, override

from pydantic import TypeAdapter

from domain_kernel.discovery.application.codecs.structured_output import StructuredOutput
from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.policies.evidence import (
    schema_evidence_policy as schema_evidence,
)
from domain_kernel.discovery.application.protocols.model_gateway import ModelGateway
from domain_kernel.discovery.domain.policies.schema_discovery_policy import SchemaDiscoveryPolicy
from domain_kernel.discovery.infrastructure.langgraph.discovery_stage import DiscoveryStage
from domain_kernel.discovery.infrastructure.langgraph.execution import _Execution
from domain_kernel.discovery.infrastructure.langgraph.lang_graph import _LangGraph
from domain_kernel.discovery.infrastructure.langgraph.lang_graph_configuration import (
    LangGraphConfiguration,
)
from domain_kernel.discovery.infrastructure.langgraph.stage_helpers import StageHelpers
from domain_kernel.discovery.infrastructure.langgraph.state import _State
from domain_kernel.discovery.infrastructure.local_replay_gateway import LocalReplayGateway
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.errors.missing_capability_error import MissingCapabilityError

if TYPE_CHECKING:
    from collections.abc import (
        Awaitable,
        Callable,
    )

    from domain_kernel.discovery.application.requests.model_request import ModelRequest
    from domain_kernel.discovery.application.results.model_response import ModelResponse


@dataclass(frozen=True, kw_only=True)
class LangGraphDiscoveryGateway(LangGraphConfiguration, ModelGateway):
    """Process a scoped discovery request with local, resumable stage receipts.

    Use a private directory per tenant and a profile identifying the underlying
    endpoint, model and inference settings. Retained stage responses enable replay.
    The stage timeout caps each provider call within the client's inference budget.
    """

    @override
    async def generate(self, *, request: ModelRequest) -> ModelResponse:
        """Execute or replay the captured discovery graph and return its typed provider response."""
        if request.provider_stage in (
            *SchemaDiscoveryPolicy.COMPACT_STAGES,
            schema_evidence.MAPPING_STAGE,
        ):
            return await self._generate_schema(
                request=request, stage=DiscoveryStage(request.provider_stage)
            )

        try:
            api = import_module("langgraph.graph")
        except ImportError:
            raise MissingCapabilityError(message="Install the discovery-workflow extra.") from None

        if not isinstance(api, _LangGraph):
            raise MissingCapabilityError(message="Install a compatible LangGraph workflow extra.")

        if request.response_schema_json != StructuredOutput.response_schema():
            raise InferenceError(message="Select the staged executor matching the proposal schema.")

        execution = _Execution(config=self, request=request)
        graph = api.StateGraph(_State)
        stages = self._stages(execution=execution)
        state: _State = {"batches": StageHelpers.groups(request, self.batch_bytes)}
        saved = await execution.checkpoint.restore()
        previous = api.START
        for name, node in stages:
            if saved is not None:
                if name == saved.stage:
                    state = {"batches": saved.batches}
                    saved = None
                continue

            _ = graph.add_node(name, execution.checkpoint.checkpointed(name, node))
            _ = graph.add_edge(previous, name)
            previous = name

        if saved is not None:
            raise InferenceError(message="Unknown stage in the saved graph checkpoint.")

        if previous != api.START:
            _ = graph.add_edge(previous, api.END)
            state = _STATE.validate_python(await graph.compile().ainvoke(state))

        return await asyncio.to_thread(execution.assembly.finish, batches=state["batches"])

    async def _generate_schema(
        self, *, request: ModelRequest, stage: DiscoveryStage
    ) -> ModelResponse:
        """Route a captured schema stage through its exact provider journal."""
        if not self.supports_schema_discovery:
            raise MissingCapabilityError(message="Use a schema-capable discovery gateway.")

        envelope = (
            request.instructions,
            request.context_json,
            request.response_schema_json,
            tuple(item.text for item in request.inputs),
        )
        if (
            len(CanonicalJson.encode(value=RecordCodec.to_value(value=envelope)))
            > self.max_request_bytes
        ):
            raise InferenceError(message="The schema modeling request exceeds the SDK byte limit.")

        route = self.stage_routes.get(stage)
        profile = self.profile if route is None else route.profile

        return await LocalReplayGateway(
            path=self.directory / "schema-stages.sqlite3",
            # This is a journal namespace, not the workflow policy version.
            profile=f"{profile}/schema-discovery-v1/{stage.value}",
            gateway=self.gateway if route is None else route.gateway,
            retain_responses=self.retain_responses,
            max_attempts=1,
        ).generate(
            request=replace(
                request,
                timeout_seconds=min(
                    request.timeout_seconds,
                    self.stage_timeout_seconds
                    or SchemaDiscoveryPolicy.DISCOVERY_STAGE_TIMEOUT_SECONDS,
                ),
            )
        )

    def _stages(
        self, *, execution: _Execution
    ) -> tuple[tuple[str, Callable[[_State], Awaitable[_State]]], ...]:
        """Select the ordered graph stages for the configured workflow and continuation."""
        initial = (("extract", execution.extraction.extract),)
        verification = (
            ("verify", execution.verification.verify),
            ("repair", execution.verification.repair),
        )
        coverage = (("coverage", execution.extraction.coverage),)
        final = (
            ("reconcile", execution.relationships.reconcile),
            ("edges", execution.relationships.check_edges),
        )
        stages = (
            (
                *initial,
                *verification,
                ("targeted-coverage", execution.extraction.targeted_coverage),
                *final,
            )
            if self.targeted_recovery
            else (*initial, *coverage, *verification, *final)
        )
        if execution.state.request.discovery_continuation:
            if not self.resumable_omissions:
                raise InferenceError(message="Use the original resumable discovery profile.")

            stages = (
                ("coverage-continuation", execution.extraction.continue_coverage),
                *verification,
                *final,
            )

        if self.held_endpoint_repair:
            stages = (*stages, ("held-endpoints", execution.held.recover_held_endpoints))

        if self.focused_omission_recovery and not execution.state.request.discovery_continuation:
            stages = (*stages, ("focused-omissions", execution.omissions.recover_focused_omissions))

        return stages


_STATE = TypeAdapter(_State)
