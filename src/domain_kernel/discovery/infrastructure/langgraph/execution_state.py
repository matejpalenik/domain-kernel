"""Own the captured request and mutable state shared by its graph stages."""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from time import monotonic
from typing import TYPE_CHECKING, final

from domain_kernel.discovery.application.policies.claims import (
    aggregate_verification_policy as aggregate_verification,
)
from domain_kernel.discovery.application.policies.claims.claim_extraction_policy import (
    ALIGNED_ENDPOINTS,
    CHECK_EDGES,
    COLLAPSED_ENDPOINTS,
    CONFIRM_SELF_ACTION,
    EXTRACT,
    INITIAL_EXTRACTION,
    OMISSIONS,
    RECONCILE,
    REPAIR,
    VERIFY,
    VERIFY_ALIAS_IDENTITY,
)
from domain_kernel.discovery.application.policies.coverage import (
    focused_omissions_policy as focused_omissions,
)
from domain_kernel.discovery.application.policies.coverage import (
    omission_windows_policy as omission_windows,
)
from domain_kernel.discovery.application.policies.endpoints import (
    endpoint_contract_policy as endpoint_contract,
)
from domain_kernel.discovery.application.policies.endpoints import (
    held_endpoints_policy as held_endpoints,
)
from domain_kernel.discovery.application.policies.evidence import (
    evidence_binding_policy as evidence_binding,
)
from domain_kernel.discovery.application.schemas.aggregate.verdicts import (
    Verdicts as AggregateVerificationVerdicts,
)
from domain_kernel.discovery.application.schemas.claims.action_confirmations import (
    ActionConfirmations,
)
from domain_kernel.discovery.application.schemas.claims.alias_identity_witness import (
    AliasIdentityWitness,
)
from domain_kernel.discovery.application.schemas.claims.aliases import Aliases
from domain_kernel.discovery.application.schemas.claims.bound_claims import BoundClaims
from domain_kernel.discovery.application.schemas.claims.bound_repairs import BoundRepairs
from domain_kernel.discovery.application.schemas.claims.claims import Claims
from domain_kernel.discovery.application.schemas.claims.repairs import Repairs
from domain_kernel.discovery.application.schemas.claims.verdicts import Verdicts
from domain_kernel.discovery.application.schemas.endpoints.endpoint_verdicts import EndpointVerdicts
from domain_kernel.discovery.application.schemas.held.recovery import Recovery
from domain_kernel.discovery.application.state.endpoint_index import EndpointIndex
from domain_kernel.discovery.infrastructure import openai_decisions
from domain_kernel.discovery.infrastructure.checkpoint.stage_checkpoints import StageCheckpoints
from domain_kernel.discovery.infrastructure.decisions.gate import Gate
from domain_kernel.discovery.infrastructure.decisions.gateway import Gateway
from domain_kernel.discovery.infrastructure.langgraph.context import _Context
from domain_kernel.discovery.infrastructure.langgraph.stage_helpers import (
    _TARGETED_RECOVERY,
)
from domain_kernel.discovery.infrastructure.local_replay_gateway import LocalReplayGateway
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing
from domain_kernel.sources.domain.parsed import DocumentSpan

if TYPE_CHECKING:
    from domain_kernel.discovery.application.requests.inference_input import InferenceInput
    from domain_kernel.discovery.application.requests.model_request import ModelRequest
    from domain_kernel.discovery.application.schemas.claims.alias import Alias
    from domain_kernel.discovery.application.schemas.claims.anchor import Anchor
    from domain_kernel.discovery.application.schemas.claims.finding import Finding
    from domain_kernel.discovery.application.schemas.claims.verified_alias import VerifiedAlias
    from domain_kernel.discovery.application.schemas.decisions.audit import Audit
    from domain_kernel.discovery.application.schemas.omissions.follow_up import FollowUp
    from domain_kernel.discovery.application.schemas.omissions.window_receipt import WindowReceipt
    from domain_kernel.discovery.infrastructure.checkpoint.receipt import Receipt
    from domain_kernel.discovery.infrastructure.langgraph.lang_graph_configuration import (
        LangGraphConfiguration,
    )
    from domain_kernel.sources.domain.models import SourceRevision


@final
class ExecutionState:
    """Own the captured request and mutable state shared by its graph stages."""

    def __init__(self, *, config: LangGraphConfiguration, request: ModelRequest) -> None:
        """Capture routing, replay identity, and evidence indexes for one request."""
        self.config = config
        self.request = request
        contract = config.binding_contract or ""
        self.source_identity_policy = config.source_identity_policy()
        self.stable_binding = contract == endpoint_contract.VERSION
        self.repaired_binding = contract == endpoint_contract.REPAIR_VERSION
        self.uses_mention_table = bool(contract) and not self.repaired_binding
        self.repair_index = EndpointIndex(inputs=request.inputs) if self.repaired_binding else None
        self.alias_index = self.repair_index
        if self.source_identity_policy:
            self.alias_index = EndpointIndex(inputs=request.inputs)

        self.recording = LocalReplayGateway(
            path=config.directory / "stages.sqlite3",
            profile=f"{config.profile}/{contract}" if contract else config.profile,
            gateway=config.gateway,
            retain_responses=config.retain_responses,
            max_attempts=config.stage_max_attempts or 1,
        )
        self.stage_recordings = {
            stage: LocalReplayGateway(
                path=config.directory / "stage-routes.sqlite3",
                profile=Hashing.hash_json(
                    value=(stage.value, route.profile, contract)
                    if contract
                    else (stage.value, route.profile)
                ).value,
                gateway=route.gateway,
                retain_responses=config.retain_responses,
                max_attempts=config.stage_max_attempts or 1,
            )
            for stage, route in config.stage_routes.items()
        }
        routing = tuple(
            sorted((stage.value, r.profile) for stage, r in config.stage_routes.items())
        )
        self.slots = asyncio.Semaphore(config.concurrency)
        self.receipts: list[Receipt] = []
        self.decisions_audit: Audit | None = None
        self.decisions_gate: Gate | None = None
        if config.decisions_active:
            provider = config.decision_provider()
            self.decisions_gate = Gate(
                journal=LocalReplayGateway(
                    path=config.directory / "endpoint-decisions.sqlite3",
                    profile=openai_decisions.PROFILE,
                    gateway=None if provider is None else Gateway(api_key=provider.api_key),
                    retain_responses=config.retain_responses,
                ),
                slots=self.slots,
                max_request_bytes=config.max_request_bytes,
                stage_timeout_seconds=config.standalone_timeout,
            )

        self.held_recovery = Recovery()
        self.omission_windows: list[WindowReceipt] = []
        self.broad_omission_timed_out = False
        self.deferred_omissions_use_provider_limit = (
            bool(request.discovery_continuation) and config.deferred_omissions_use_provider_limit
        )
        self.focused_omissions: list[FollowUp] = []
        self.omission_calls: dict[SourceRevision, int] = defaultdict(int)
        self.started = monotonic()
        intent = Hashing.hash_json(
            value=RecordCodec.to_value(
                value=(
                    "document-graph-v15-alias-proof",
                    *(("adjacent-split-context-v1",) if config.preserve_split_context else ()),
                    *((openai_decisions.PROFILE,) if config.decisions_active else ()),
                    *((self.source_identity_policy,) if self.source_identity_policy else ()),
                    *((_TARGETED_RECOVERY,) if config.targeted_recovery else ()),
                    *(
                        (
                            omission_windows.VERSION,
                            request.discovery_continuation,
                            request.discovery_pending_concepts,
                        )
                        if config.resumable_omissions
                        else ()
                    ),
                    *(
                        ("deferred-omissions-provider-output-limit",)
                        if self.deferred_omissions_use_provider_limit
                        else ()
                    ),
                    *(
                        (
                            held_endpoints.VERSION,
                            request.approved_concept_aliases,
                            request.approved_concept_pins,
                            request.discovery_output_bytes,
                        )
                        if config.held_endpoint_repair
                        else ()
                    ),
                    *(
                        (
                            focused_omissions.VERSION,
                            focused_omissions.EXTRACT,
                            focused_omissions.VERIFY,
                            focused_omissions.ENDPOINTS,
                            request.discovery_output_bytes,
                        )
                        if config.focused_omission_recovery
                        else ()
                    ),
                    config.verification,
                    (
                        aggregate_verification.VERIFY,
                        aggregate_verification.CHECK_EDGES,
                        json.dumps(AggregateVerificationVerdicts.model_json_schema()),
                    )
                    if config.verification == "aggregate"
                    else None,
                    (
                        INITIAL_EXTRACTION,
                        EXTRACT,
                        OMISSIONS,
                        VERIFY,
                        REPAIR,
                        RECONCILE,
                        VERIFY_ALIAS_IDENTITY,
                        CHECK_EDGES,
                        ALIGNED_ENDPOINTS,
                        COLLAPSED_ENDPOINTS,
                        CONFIRM_SELF_ACTION,
                    ),
                    tuple(
                        json.dumps(schema.model_json_schema())
                        for schema in (
                            Claims,
                            Verdicts,
                            Aliases,
                            AliasIdentityWitness,
                            Repairs,
                            ActionConfirmations,
                        )
                    ),
                    request.request_id,
                    request.scope,
                    config.profile,
                    config.batch_bytes,
                    config.max_request_bytes,
                    request.instructions,
                    request.context_json,
                    request.response_schema_json,
                    None
                    if config.mention_detector is None
                    else (config.mention_detector.profile, config.mention_detector.labels),
                    tuple((p.text, p.evidence) for p in request.inputs),
                    *((routing,) if routing else ()),
                    *(
                        (
                            contract,
                            evidence_binding.MINING,
                            evidence_binding.CHECK,
                            json.dumps(BoundClaims.model_json_schema()),
                            json.dumps(BoundRepairs.model_json_schema()),
                            *(
                                (
                                    endpoint_contract.VERIFY_ENDPOINTS,
                                    endpoint_contract.MINING,
                                    json.dumps(EndpointVerdicts.model_json_schema()),
                                    request.approved_concept_pins,
                                )
                                if self.stable_binding
                                else ()
                            ),
                        )
                        if contract
                        else ()
                    ),
                )
            )
        )
        self.checkpoint_key = intent.value.removeprefix("sha256:")
        self.checkpoints = StageCheckpoints(
            directory=config.directory / "checkpoints", key=self.checkpoint_key
        )
        self.aliases: dict[str, Alias | VerifiedAlias] = {}
        self.edge_findings: dict[str, Finding] = {}
        self.endpoint_evidence: dict[str, list[Anchor]] = {}
        self.approved = {
            item.name
            for item in _Context.model_validate_json(request.context_json or "{}").approved_meanings
            if item.kind == "concept"
        }
        self.pending_concepts = {
            name: (identity, meaning)
            for name, identity, meaning in request.discovery_pending_concepts
            if name not in self.approved
        }
        self.approved_keys = {
            name: endpoint_contract.EndpointContractPolicy.approved_key(
                identity=identity, revision=revision
            )
            for name, identity, revision in request.approved_concept_pins
            if name in self.approved
        }
        self.pages: dict[tuple[object, int], int] = {}
        for i, part in enumerate(request.inputs, 1):
            evidence = part.evidence[0]
            loc = evidence.locator
            if isinstance(loc, DocumentSpan) and loc.section is None and loc.page is not None:
                self.pages[evidence.source, loc.page] = i

    def part(self, index: int) -> InferenceInput:
        """Read an issued inference passage by its one-based citation index."""
        return self.request.inputs[index - 1]
