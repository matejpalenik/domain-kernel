"""Validated routing and replay configuration for staged discovery."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import inf
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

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
from domain_kernel.discovery.application.policies.evidence import (
    schema_evidence_policy as schema_evidence,
)
from domain_kernel.discovery.application.protocols.schema_discovery_gateway import (
    SchemaDiscoveryGateway,
)
from domain_kernel.discovery.domain.policies.schema_discovery_policy import SchemaDiscoveryPolicy
from domain_kernel.discovery.infrastructure import openai_decisions
from domain_kernel.discovery.infrastructure.langgraph.discovery_stage import DiscoveryStage
from domain_kernel.discovery.infrastructure.langgraph.discovery_stage_route import (
    DiscoveryStageRoute,
)
from domain_kernel.shared.domain.codecs.record_codec import RecordCodec
from domain_kernel.shared.hashing import Hashing
from domain_kernel.shared.validators.runtime_type_validation import RuntimeTypeValidation

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from domain_kernel.discovery.application.protocols.model_gateway import ModelGateway
    from domain_kernel.discovery.infrastructure.litellm_gateway import LiteLLMGateway
    from domain_kernel.discovery.infrastructure.named_entity_hints import NamedEntityHints

_MAX_ENDPOINT_CONCURRENCY = 3


@dataclass(frozen=True, kw_only=True)
class LangGraphConfiguration:
    """Capture the provider routes, stage budgets, and durable workflow identity."""

    gateway: ModelGateway | None
    directory: Path
    profile: str
    batch_bytes: int = 48_000
    concurrency: int = 3
    max_request_bytes: int = 512_000
    mention_detector: NamedEntityHints | None = None
    retain_responses: bool = True
    verification: Literal["aggregate", "fields"] = "aggregate"
    stage_timeout_seconds: float | None = None
    stage_max_attempts: int | None = None
    preserve_split_context: bool = False
    evidence_bound: bool | None = None
    binding_version: Literal["v1", "v2", "v3"] | None = None
    targeted_recovery: bool = False
    proposal_batching: bool = False
    held_endpoint_repair: bool = False
    focused_omission_recovery: bool = False
    scope_shadow: bool = False
    decisions_enabled: bool | None = None
    resumable_omissions: bool = False
    deferred_omissions_use_provider_limit: bool = False
    endpoint_concurrency: int = 1
    stage_routes: Mapping[DiscoveryStage, DiscoveryStageRoute] = field(
        default_factory=dict[DiscoveryStage, DiscoveryStageRoute], hash=False
    )

    def __post_init__(self) -> None:
        """Validate the bounds before opening a journal or scheduling work."""
        if self.verification not in ("aggregate", "fields"):
            raise ValueError("Choose aggregate or fields verification.")

        if self.evidence_bound and self.verification != "aggregate":
            raise ValueError("Use aggregate verification for evidence-bound discovery.")

        if self.binding_version not in (None, "v1", "v2", "v3"):
            raise ValueError("Choose a supported evidence binding version.")

        if self.batch_proposals and self.source_identity_policy() is None:
            raise ValueError(
                "Use proposal batching or targeted recovery with default aggregate discovery."
            )

        self._check_recovery_profile()
        if type(self.batch_bytes) is not int or self.batch_bytes < 1:
            raise ValueError("Set a positive batch byte limit.")

        if type(self.max_request_bytes) is not int or self.max_request_bytes <= 0:
            raise ValueError("Set a positive serialized request limit.")

        if type(self.concurrency) is not int or self.concurrency < 1:
            raise ValueError("Set positive inference concurrency.")

        self._normalize_stage_timeout()
        routes = dict(self.stage_routes)
        for stage, route in routes.items():
            RuntimeTypeValidation.require_exact(
                value=stage, expected=DiscoveryStage, field="Discovery stage"
            )
            RuntimeTypeValidation.require_exact(
                value=route, expected=DiscoveryStageRoute, field="Stage route"
            )

        object.__setattr__(self, "stage_routes", MappingProxyType(routes))

    def _normalize_stage_timeout(self) -> None:
        """Validate and store the finite per-stage provider timeout."""
        if (timeout := self.stage_timeout_seconds) is None:
            return

        if type(timeout) not in (int, float) or not 0 < timeout < inf:
            raise ValueError("Set a positive finite stage timeout in seconds.")

        object.__setattr__(self, "stage_timeout_seconds", float(timeout))

    def _check_recovery_profile(self) -> None:
        """Validate that the recovery settings support the selected graph profile."""
        if self.stage_max_attempts is not None and (
            type(self.stage_max_attempts) is not int or self.stage_max_attempts < 1
        ):
            raise ValueError("Allow at least one provider attempt per discovery stage request.")

        RuntimeTypeValidation.require_exact(
            value=self.preserve_split_context, expected=bool, field="Split context"
        )
        if self.decisions_enabled is not None:
            RuntimeTypeValidation.require_exact(
                value=self.decisions_enabled, expected=bool, field="Endpoint Decisions"
            )

        if self.scope_shadow and not self.retain_responses:
            raise ValueError("Retain the private discovery audit to use scope shadow mode.")

        if self.deferred_omissions_use_provider_limit and not self.resumable_omissions:
            raise ValueError("Use resumable omissions to change the deferred window output limit.")

        if self.held_endpoint_repair and (not self.proposal_batching or self.targeted_recovery):
            raise ValueError("Use held endpoint repair with proposal batching and broad coverage.")

        if self.resumable_omissions and (
            not self.proposal_batching or self.targeted_recovery or not self.retain_responses
        ):
            raise ValueError(
                "Use resumable omissions with retained receipts, batching and broad coverage."
            )

        if self.focused_omission_recovery and (
            not self.proposal_batching or self.targeted_recovery or not self.retain_responses
        ):
            raise ValueError(
                "Use focused omissions with retained receipts, batching and broad coverage."
            )

        if (
            type(self.endpoint_concurrency) is not int
            or not 1 <= self.endpoint_concurrency <= _MAX_ENDPOINT_CONCURRENCY
        ):
            raise ValueError("Use between one and three concurrent endpoint groups.")

    @property
    def batch_proposals(self) -> bool:
        """Store proposals in bounded batches under one draft."""
        return self.targeted_recovery or self.proposal_batching

    @property
    def binding_contract(self) -> str | None:
        """Select the requested evidence-bound relationship contract."""
        if self.verification != "aggregate" or self.evidence_bound is False:
            return None

        if self.binding_version is None:
            return endpoint_contract.VERSION if self.evidence_bound is True else None

        if self.binding_version == "v3":
            return endpoint_contract.REPAIR_VERSION

        return (
            endpoint_contract.VERSION if self.binding_version == "v2" else evidence_binding.VERSION
        )

    @property
    def decisions_active(self) -> bool:
        """Use Decisions only for the built-in direct OpenAI workflow or explicit replay."""
        if self.decisions_enabled is False or self.source_identity_policy() is None:
            return False

        if self.decision_provider() is not None:
            return True

        return (
            self.decisions_enabled is True
            and self.gateway is None
            and all(route.gateway is None for route in self.stage_routes.values())
        )

    @property
    def supports_schema_discovery(self) -> bool:
        """Accept the current stages on their effective provider or replay routes."""
        for stage in (*SchemaDiscoveryPolicy.COMPACT_STAGES, schema_evidence.MAPPING_STAGE):
            route = self.stage_routes.get(DiscoveryStage(stage))
            gateway = self.gateway if route is None else route.gateway
            if gateway is not None and (
                not isinstance(gateway, SchemaDiscoveryGateway)
                or not gateway.supports_schema_discovery
            ):
                return False

        return True

    @property
    def discovery_stage_attempts(self) -> int:
        """Allow the SDK to honor a stricter host retry budget."""
        return self.stage_max_attempts or SchemaDiscoveryPolicy.DISCOVERY_STAGE_ATTEMPTS

    @property
    def standalone_timeout(self) -> float:
        """Return the deadline used by the standalone proposal extractor."""
        return self.stage_timeout_seconds or 300.0

    @property
    def discovery_profile(self) -> str | None:
        """Pin the workflow policy, provider, and request bounds for resumable discovery."""
        contract = self.source_identity_policy() or self.binding_contract
        if contract is None or contract == evidence_binding.VERSION:
            return None

        return Hashing.hash_json(
            value=RecordCodec.to_value(
                value=(
                    contract,
                    self.profile,
                    self.batch_bytes,
                    self.max_request_bytes,
                    self.standalone_timeout,
                    tuple(
                        sorted(
                            (stage.value, route.profile)
                            for stage, route in self.stage_routes.items()
                        )
                    ),
                    (self.mention_detector.profile, self.mention_detector.labels)
                    if self.mention_detector is not None
                    else None,
                    *(
                        ("proposal-batching-v1",)
                        if self.proposal_batching and not self.targeted_recovery
                        else ()
                    ),
                    *((held_endpoints.VERSION,) if self.held_endpoint_repair else ()),
                    *((omission_windows.VERSION,) if self.resumable_omissions else ()),
                    *((focused_omissions.VERSION,) if self.focused_omission_recovery else ()),
                    *(("adjacent-split-context-v1",) if self.preserve_split_context else ()),
                    *((self.endpoint_concurrency,) if self.endpoint_concurrency != 1 else ()),
                    *((openai_decisions.PROFILE,) if self.decisions_active else ()),
                ),
            ),
        ).value

    def source_identity_policy(self) -> str | None:
        """Select the configured source identity policy."""
        if (
            self.verification == "aggregate"
            and self.evidence_bound is None
            and self.binding_version is None
        ):
            return "targeted-recovery-v3" if self.targeted_recovery else "legacy-source-identity-v1"

        return None

    def decision_provider(self) -> LiteLLMGateway | None:
        """Select the provider eligible to make endpoint decisions."""
        if self.gateway is None and DiscoveryStage.ENDPOINTS not in self.stage_routes:
            return None

        primary = [] if self.gateway is None else [self.gateway]
        return openai_decisions.OpenAIDecisions.official_provider(
            [*primary, *(route.gateway for route in self.stage_routes.values())]
        )
