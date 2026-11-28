"""Discovery gate."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, replace
from time import monotonic
from typing import TYPE_CHECKING

from pydantic import ValidationError

from domain_kernel.discovery.application.errors.inference_error import InferenceError
from domain_kernel.discovery.application.policies.endpoints import (
    endpoint_decisions_policy as endpoint_decisions,
)
from domain_kernel.discovery.application.requests.inference_input import InferenceInput
from domain_kernel.discovery.application.schemas.decisions.call_receipt import CallReceipt
from domain_kernel.discovery.application.schemas.decisions.reply import Reply
from domain_kernel.discovery.infrastructure.openai_decisions import (
    PROFILE,
    OpenAIDecisions,
)
from domain_kernel.shared.canonical_json import CanonicalJson
from domain_kernel.shared.hashing import Hashing

if TYPE_CHECKING:
    from collections.abc import Sequence

    from domain_kernel.discovery.application.requests.model_request import ModelRequest
    from domain_kernel.discovery.application.schemas.decisions.audit import Audit
    from domain_kernel.discovery.application.value_objects.endpoint_decision_candidate import (
        EndpointDecisionCandidate,
    )
    from domain_kernel.discovery.infrastructure.local_replay_gateway import LocalReplayGateway


_MAX_SECONDS = 5.0
_MAX_PACKET_BYTES = 16 * 1024


@dataclass(frozen=True, kw_only=True)
class Gate:
    """Run bounded classification while reserving the rest of the deadline for fallback."""

    journal: LocalReplayGateway
    slots: asyncio.Semaphore
    max_request_bytes: int
    stage_timeout_seconds: float

    async def route(
        self,
        *,
        request: ModelRequest,
        audit: Audit,
        candidates: Sequence[EndpointDecisionCandidate],
        started: float,
    ) -> set[str]:
        """Return IDs with sufficient Decisions support and retain the reason for every route."""
        remaining = request.timeout_seconds - (monotonic() - started)
        deadline = monotonic() + min(
            _MAX_SECONDS, self.stage_timeout_seconds, request.timeout_seconds / 10, remaining / 4
        )
        outcomes: dict[str, tuple[str, float | None]] = {}
        for group in OpenAIDecisions.same_revision(candidates=candidates):
            ids = tuple(c.claim.claim_id for c in group)
            packet = CanonicalJson.encode(
                value=endpoint_decisions.EndpointDecisionsPolicy.body(group)
            )
            if len(packet) > min(self.max_request_bytes, _MAX_PACKET_BYTES):
                outcomes.update(dict.fromkeys(ids, ("packet_limit", None)))
                continue

            if deadline <= monotonic():
                outcomes.update(dict.fromkeys(ids, ("gate_deadline", None)))
                continue

            outcomes.update(
                await self._classify(
                    audit=audit,
                    pending=replace(
                        request,
                        instructions=PROFILE,
                        context_json=packet.decode(),
                        response_schema_json=json.dumps(Reply.model_json_schema()),
                        inputs=tuple(
                            InferenceInput(text=c.quote, evidence=c.passage.evidence) for c in group
                        ),
                        max_output_tokens=None,
                        use_provider_output_limit=False,
                        retry_cancelled=True,
                    ),
                    ids=ids,
                    digest=Hashing.hash_bytes(content=packet).value,
                    deadline=deadline,
                )
            )

        bypassed: set[str] = set()
        for item in audit.routes:
            if decision := outcomes.get(item.claim_id):
                item.reason, item.support = decision
                if item.reason == "supported":
                    bypassed.add(item.claim_id)

        return bypassed

    async def _classify(
        self,
        *,
        audit: Audit,
        pending: ModelRequest,
        ids: tuple[str, ...],
        digest: str,
        deadline: float,
    ) -> dict[str, tuple[str, float | None]]:
        """Request and validate decisions for a bounded batch of exact endpoint occurrences."""
        response = None

        try:
            async with asyncio.timeout_at(
                asyncio.get_running_loop().time() + deadline - monotonic()
            ):
                async with self.slots:
                    response = await self.journal.generate(
                        request=replace(
                            pending, timeout_seconds=max(0.001, deadline - monotonic() - 0.02)
                        )
                    )

            reply = Reply.model_validate_json(response.output_json)
        except TimeoutError:
            reply = Reply(status="timeout", seconds=0)
        except ValidationError:
            reply = Reply(status="malformed", seconds=0)
        except (InferenceError, OSError):
            reply = Reply(status="unavailable", seconds=0)

        audit.calls.append(
            CallReceipt(
                request_digest=digest,
                claim_ids=ids,
                status=reply.status,
                seconds=reply.seconds if response is not None else None,
                provider_request_id=None if response is None else response.provider_request_id,
                input_tokens=None if response is None else response.input_tokens,
                output_tokens=None if response is None else response.output_tokens,
            )
        )

        return endpoint_decisions.EndpointDecisionsPolicy.outcomes(reply=reply, ids=ids)
